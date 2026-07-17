"""
LLM 智能服务层
- 支持 Mock 模式（默认，无需 API Key）和 OpenAI 兼容模式
- 实现全链路数据采集（LLM Telemetry）
"""
import json
import time
import logging
from typing import List, Dict, Optional, Any
from datetime import datetime

from backend.config import settings
from backend.database import get_db

logger = logging.getLogger(__name__)


# ============================================================
# 链路追踪记录器
# ============================================================
def record_telemetry(
    endpoint: str,
    request_payload: str,
    response_text: str,
    response_time_ms: int,
    token_usage_input: int = 0,
    token_usage_output: int = 0,
    retry_count: int = 0,
    success: bool = True,
    error_message: str = "",
):
    """记录一次 LLM 调用的完整链路数据"""
    try:
        with get_db() as conn:
            conn.execute(
                """INSERT INTO llm_telemetry
                (endpoint, request_payload, response_text, response_time_ms,
                 token_usage_input, token_usage_output, retry_count, success, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    endpoint,
                    request_payload[:500],
                    response_text[:500],
                    response_time_ms,
                    token_usage_input,
                    token_usage_output,
                    retry_count,
                    1 if success else 0,
                    error_message[:500],
                ),
            )
    except Exception as e:
        logger.warning(f"Failed to record telemetry: {e}")


# ============================================================
# Mock LLM 服务（无需 API Key，内置词汇库）
# ============================================================
MOCK_VOCAB = {
    # 基础词库兜底
    "abandon": ("v.", "放弃；遗弃", "They had to abandon the project due to lack of funds.", "由于缺乏资金，他们不得不放弃这个项目。"),
    "ability": ("n.", "能力；才能", "She has the ability to learn languages quickly.", "她有快速学习语言的能力。"),
    "absorb": ("v.", "吸收；吸引", "Plants absorb carbon dioxide from the air.", "植物从空气中吸收二氧化碳。"),
    "abstract": ("adj.", "抽象的；理论上的", "The concept is too abstract for children to understand.", "这个概念太抽象了，孩子们理解不了。"),
    "academic": ("adj.", "学术的；学院的", "She pursued an academic career in physics.", "她从事物理学的学术生涯。"),
    "accelerate": ("v.", "加速；促进", "Economic growth accelerated after the reforms.", "改革后经济增长加速了。"),
    "access": ("n./v.", "通道；访问", "Students have free access to the library.", "学生可以免费使用图书馆。"),
    "accompany": ("v.", "陪伴；伴随", "He accompanied his mother to the hospital.", "他陪母亲去了医院。"),
    "accomplish": ("v.", "完成；实现", "She accomplished her goal of running a marathon.", "她实现了跑马拉松的目标。"),
    "accurate": ("adj.", "准确的；精确的", "The measurement needs to be accurate.", "测量需要精确。"),
    "achieve": ("v.", "达到；取得", "He worked hard to achieve his dreams.", "他努力工作以实现梦想。"),
    "acknowledge": ("v.", "承认；确认", "She acknowledged her mistake.", "她承认了自己的错误。"),
    "acquire": ("v.", "获得；学到", "She acquired a good knowledge of English.", "她学到了良好的英语知识。"),
    "adapt": ("v.", "适应；改编", "Animals must adapt to their environment.", "动物必须适应环境。"),
    "adequate": ("adj.", "足够的；适当的", "The supply is adequate for our needs.", "供应足够满足我们的需求。"),
}

# 常见词汇 POS 库
COMMON_POS = {
    "able": "adj.", "about": "prep.", "above": "prep.", "accept": "v.", "across": "prep.",
    "act": "v./n.", "add": "v.", "admit": "v.", "adopt": "v.", "affect": "v.",
    "afford": "v.", "agree": "v.", "allow": "v.", "amount": "n.", "analyze": "v.",
    "announce": "v.", "annual": "adj.", "anxious": "adj.", "apparent": "adj.",
    "appeal": "v./n.", "apply": "v.", "appreciate": "v.", "approach": "v./n.",
    "appropriate": "adj.", "approve": "v.", "argue": "v.", "arrange": "v.",
    "artificial": "adj.", "assign": "v.", "assist": "v.", "associate": "v./n.",
    "assume": "v.", "atmosphere": "n.", "attach": "v.", "attempt": "v./n.",
    "attend": "v.", "attitude": "n.", "attract": "v.", "authority": "n.",
    "available": "adj.", "avoid": "v.", "aware": "adj.", "balance": "n./v.",
    "barely": "adv.", "barrier": "n.", "behalf": "n.", "behave": "v.", "belief": "n.",
    "belong": "v.", "benefit": "n./v.", "bitter": "adj.", "blame": "v.", "bother": "v.",
    "boundary": "n.", "brilliant": "adj.", "budget": "n./v.", "burden": "n.",
    "calculate": "v.", "campaign": "n.", "capable": "adj.", "capture": "v.",
    "career": "n.", "category": "n.", "celebrate": "v.", "challenge": "n./v.",
    "character": "n.", "characteristic": "n./adj.", "circumstance": "n.",
    "claim": "v./n.", "clarify": "v.", "classic": "adj./n.", "climate": "n.",
    "collapse": "v./n.", "combine": "v.", "comment": "n./v.", "commit": "v.",
    "communicate": "v.", "community": "n.", "compare": "v.", "compete": "v.",
    "complain": "v.", "complex": "adj.", "component": "n.", "concentrate": "v.",
    "concept": "n.", "concern": "n./v.", "conclude": "v.", "conduct": "v./n.",
    "conference": "n.", "confident": "adj.", "confirm": "v.", "conflict": "n./v.",
    "confuse": "v.", "connect": "v.", "conscious": "adj.", "consequence": "n.",
    "conservative": "adj.", "consider": "v.", "consistent": "adj.",
    "constant": "adj.", "construct": "v.", "consume": "v.", "contact": "n./v.",
    "contain": "v.", "contemporary": "adj.", "content": "n./adj.", "contest": "n.",
    "context": "n.", "contract": "n./v.", "contrast": "n./v.", "contribute": "v.",
    "controversy": "n.", "conventional": "adj.", "convince": "v.",
    "cooperate": "v.", "corporate": "adj.", "correspond": "v.", "counsel": "n./v.",
    "courage": "n.", "creative": "adj.", "crisis": "n.", "criteria": "n.",
    "critical": "adj.", "cultivate": "v.", "curiosity": "n.", "current": "adj./n.",
    "debate": "n./v.", "decade": "n.", "decline": "v./n.", "decorate": "v.",
    "decrease": "v./n.", "dedicate": "v.", "defeat": "v./n.", "defend": "v.",
    "define": "v.", "definite": "adj.", "degree": "n.", "delay": "v./n.",
    "deliberate": "adj.", "delicate": "adj.", "deliver": "v.", "demand": "v./n.",
    "demonstrate": "v.", "deny": "v.", "depart": "v.", "depend": "v.",
    "deposit": "v./n.", "depress": "v.", "derive": "v.", "describe": "v.",
    "deserve": "v.", "design": "v./n.", "desperate": "adj.", "despite": "prep.",
    "destination": "n.", "destroy": "v.", "detect": "v.", "determine": "v.",
    "develop": "v.", "device": "n.", "devote": "v.", "differ": "v.",
    "dimension": "n.", "diplomatic": "adj.", "discipline": "n.", "discover": "v.",
    "discrimination": "n.", "display": "v./n.", "dispute": "n./v.",
    "distinct": "adj.", "distinguish": "v.", "distribute": "v.", "diverse": "adj.",
    "document": "n./v.", "domestic": "adj.", "dominate": "v.", "dramatic": "adj.",
    "duration": "n.", "dynamic": "adj.", "eager": "adj.", "economy": "n.",
    "educate": "v.", "efficient": "adj.", "effort": "n.", "elaborate": "adj./v.",
    "elect": "v.", "elegant": "adj.", "element": "n.", "eliminate": "v.",
    "embrace": "v.", "emerge": "v.", "emotion": "n.", "emphasis": "n.",
    "employ": "v.", "enable": "v.", "encounter": "v./n.", "encourage": "v.",
    "engage": "v.", "enormous": "adj.", "ensure": "v.", "enterprise": "n.",
    "entertain": "v.", "enthusiasm": "n.", "entire": "adj.", "entitle": "v.",
    "environment": "n.", "equip": "v.", "equivalent": "adj./n.", "error": "n.",
    "essential": "adj.", "establish": "v.", "estimate": "v./n.", "evaluate": "v.",
    "evident": "adj.", "evolve": "v.", "exact": "adj.", "examine": "v.",
    "exceed": "v.", "excellent": "adj.", "exception": "n.", "exchange": "v./n.",
    "exclude": "v.", "execute": "v.", "exercise": "n./v.", "exhibit": "v./n.",
    "exist": "v.", "expand": "v.", "expect": "v.", "expense": "n.",
    "experiment": "n./v.", "expert": "n./adj.", "explain": "v.", "explicit": "adj.",
    "exploit": "v.", "explore": "v.", "export": "v./n.", "expose": "v.",
    "extend": "v.", "extensive": "adj.", "extent": "n.", "external": "adj.",
    "extraordinary": "adj.", "extreme": "adj./n.", "facilitate": "v.",
    "faculty": "n.", "failure": "n.", "faint": "adj./v.", "fair": "adj.",
    "faith": "n.", "fashion": "n.", "fatal": "adj.", "fatigue": "n.",
    "feasible": "adj.", "feature": "n./v.", "federal": "adj.", "feedback": "n.",
    "fertile": "adj.", "fiction": "n.", "fierce": "adj.", "finance": "n./v.",
    "flexible": "adj.", "flourish": "v.", "focus": "v./n.", "forbid": "v.",
    "forecast": "v./n.", "formal": "adj.", "formula": "n.", "fortunate": "adj.",
    "foundation": "n.", "fraction": "n.", "framework": "n.", "frequency": "n.",
    "friction": "n.", "frustrate": "v.", "function": "n./v.", "fund": "n./v.",
    "fundamental": "adj.", "furthermore": "adv.", "generate": "v.", "generous": "adj.",
    "genetic": "adj.", "genius": "n.", "genuine": "adj.", "global": "adj.",
    "gradual": "adj.", "grant": "v./n.", "grasp": "v./n.", "guarantee": "v./n.",
    "guideline": "n.", "guilty": "adj.", "harmony": "n.", "harsh": "adj.",
    "hesitate": "v.", "highlight": "v./n.", "horizon": "n.", "hostile": "adj.",
    "household": "n./adj.", "humble": "adj.", "ideal": "adj./n.", "identical": "adj.",
    "identify": "v.", "ignore": "v.", "illegal": "adj.", "illustrate": "v.",
    "image": "n.", "imagination": "n.", "immediate": "adj.", "immense": "adj.",
    "immune": "adj.", "impact": "n./v.", "implement": "v./n.", "implication": "n.",
    "imply": "v.", "import": "v./n.", "impose": "v.", "impress": "v.",
    "incident": "n.", "incline": "v./n.", "include": "v.", "income": "n.",
    "incorporate": "v.", "incredible": "adj.", "independent": "adj.",
    "indicate": "v.", "individual": "adj./n.", "inevitable": "adj.",
    "influence": "n./v.", "inform": "v.", "ingredient": "n.", "inhabit": "v.",
    "inherit": "v.", "initial": "adj.", "initiate": "v.", "injure": "v.",
    "inner": "adj.", "innocent": "adj.", "innovation": "n.", "input": "n.",
    "inquiry": "n.", "insight": "n.", "inspect": "v.", "inspire": "v.",
    "install": "v.", "instinct": "n.", "institute": "n.", "instruct": "v.",
    "instrument": "n.", "insult": "v./n.", "insurance": "n.", "integrate": "v.",
    "intellectual": "adj./n.", "intelligence": "n.", "intense": "adj.",
    "intention": "n.", "interact": "v.", "interest": "n./v.",
    "interfere": "v.", "interior": "n./adj.", "internal": "adj.",
    "interpret": "v.", "interrupt": "v.", "interval": "n.",
    "intervene": "v.", "intimate": "adj.", "introduce": "v.", "invade": "v.",
    "invest": "v.", "investigate": "v.", "investment": "n.", "invisible": "adj.",
    "involve": "v.", "isolate": "v.", "issue": "n./v.", "joint": "n./adj.",
    "journal": "n.", "judgment": "n.", "justify": "v.", "keen": "adj.",
    "knowledge": "n.", "label": "n./v.", "labor": "n./v.", "landscape": "n.",
    "launch": "v./n.", "layer": "n.", "layout": "n.", "leading": "adj.",
    "league": "n.", "legal": "adj.", "legend": "n.", "legislation": "n.",
    "legitimate": "adj.", "leisure": "n.", "liberal": "adj.", "liberty": "n.",
    "likely": "adj./adv.", "likewise": "adv.", "limit": "v./n.", "link": "v./n.",
    "literacy": "n.", "literary": "adj.", "literature": "n.", "logic": "n.",
    "logical": "adj.", "loosen": "v.", "luxury": "n.", "machinery": "n.",
    "magic": "n./adj.", "maintain": "v.", "major": "adj./n.", "manage": "v.",
    "manipulate": "v.", "manner": "n.", "manufacture": "v./n.",
    "margin": "n.", "massive": "adj.", "mate": "n.", "material": "n./adj.",
    "mature": "adj.", "maximum": "adj./n.", "mechanism": "n.", "medium": "n./adj.",
    "mental": "adj.", "mention": "v./n.", "merchant": "n.", "mere": "adj.",
    "merely": "adv.", "merit": "n./v.", "method": "n.", "migrant": "n./adj.",
    "mild": "adj.", "military": "adj./n.", "mineral": "n.", "minimal": "adj.",
    "minimum": "n./adj.", "minor": "adj./n.", "minority": "n.", "miracle": "n.",
    "miserable": "adj.", "mission": "n.", "mobile": "adj.", "moderate": "adj.",
    "modest": "adj.", "modify": "v.", "monitor": "v./n.", "moral": "adj./n.",
    "moreover": "adv.", "motion": "n.", "motivate": "v.", "motive": "n.",
    "multiple": "adj.", "mutual": "adj.", "mystery": "n.", "narrow": "adj./v.",
    "nasty": "adj.", "nationality": "n.", "natural": "adj.", "nature": "n.",
    "navy": "n.", "necessary": "adj.", "negative": "adj.", "neglect": "v./n.",
    "negotiate": "v.", "nerve": "n.", "network": "n.", "neutral": "adj.",
    "nevertheless": "adv.", "noble": "adj./n.", "normal": "adj./n.",
    "notable": "adj.", "note": "n./v.", "notice": "v./n.", "notion": "n.",
    "novel": "n./adj.", "nuclear": "adj.", "numerous": "adj.", "nursery": "n.",
    "obey": "v.", "object": "n./v.", "objective": "n./adj.", "obligation": "n.",
    "observe": "v.", "obstacle": "n.", "obvious": "adj.", "occasion": "n.",
    "occupy": "v.", "offend": "v.", "offense": "n.", "official": "n./adj.",
    "ongoing": "adj.", "operate": "v.", "opinion": "n.", "opponent": "n.",
    "opportunity": "n.", "oppose": "v.", "opposite": "adj./n.", "optimism": "n.",
    "option": "n.", "orbit": "n./v.", "organ": "n.", "organization": "n.",
    "orient": "v./n.", "origin": "n.", "original": "adj.", "outcome": "n.",
    "outline": "n./v.", "output": "n.", "outstanding": "adj.", "overall": "adj./adv.",
    "overcome": "v.", "overlook": "v.", "overseas": "adv./adj.", "owe": "v.",
    "pace": "n./v.", "painful": "adj.", "panel": "n.", "paradox": "n.",
    "parallel": "adj./n.", "participate": "v.", "particular": "adj.",
    "partly": "adv.", "partner": "n.", "passion": "n.", "passive": "adj.",
    "path": "n.", "patience": "n.", "pattern": "n.", "pause": "v./n.",
    "peak": "n./adj.", "penalty": "n.", "perceive": "v.", "percent": "n.",
    "perfect": "adj./v.", "perform": "v.", "period": "n.", "permanent": "adj.",
    "permit": "v./n.", "persist": "v.", "personality": "n.", "perspective": "n.",
    "persuade": "v.", "phase": "n.", "phenomenon": "n.", "philosophy": "n.",
    "phrase": "n.", "physical": "adj.", "pile": "n./v.", "pilot": "n./v.",
    "plain": "adj./n.", "planet": "n.", "plant": "n./v.", "platform": "n.",
    "pleasure": "n.", "pledge": "v./n.", "plot": "n./v.", "plug": "n./v.",
    "plunge": "v.", "plus": "prep./adj.", "poetry": "n.", "poison": "n./v.",
    "policy": "n.", "polish": "v./adj.", "poll": "n./v.", "pollution": "n.",
    "popular": "adj.", "portion": "n.", "portrait": "n.", "pose": "v./n.",
    "position": "n.", "positive": "adj.", "possess": "v.", "potential": "adj./n.",
    "pour": "v.", "poverty": "n.", "power": "n.", "practical": "adj.",
    "practice": "n./v.", "praise": "v./n.", "pray": "v.", "precede": "v.",
    "precious": "adj.", "precise": "adj.", "predict": "v.", "prefer": "v.",
    "pregnant": "adj.", "prejudice": "n.", "premise": "n.", "premium": "n./adj.",
    "prepare": "v.", "prescribe": "v.", "presence": "n.", "present": "adj./n./v.",
    "preserve": "v.", "pressure": "n.", "presume": "v.", "prevail": "v.",
    "prevent": "v.", "previous": "adj.", "pride": "n.", "primarily": "adv.",
    "primary": "adj.", "prime": "adj./n.", "principal": "adj./n.",
    "principle": "n.", "prior": "adj.", "priority": "n.", "privilege": "n.",
    "probable": "adj.", "proceed": "v.", "process": "n./v.", "produce": "v./n.",
    "profession": "n.", "professional": "adj./n.", "profit": "n./v.",
    "profound": "adj.", "program": "n./v.", "progress": "n./v.",
    "prohibit": "v.", "project": "n./v.", "prominent": "adj.", "promise": "v./n.",
    "promote": "v.", "prompt": "v./adj.", "proof": "n.", "proper": "adj.",
    "property": "n.", "proportion": "n.", "proposal": "n.", "propose": "v.",
    "prospect": "n.", "prosperity": "n.", "protect": "v.", "protest": "v./n.",
    "prove": "v.", "provide": "v.", "province": "n.", "provoke": "v.",
    "psychological": "adj.", "public": "adj./n.", "publication": "n.",
    "publish": "v.", "pulse": "n.", "pump": "n./v.", "purchase": "v./n.",
    "pursue": "v.", "puzzle": "v./n.", "qualify": "v.", "quantity": "n.",
    "quote": "v./n.", "radical": "adj.", "raise": "v.", "random": "adj.",
    "range": "n./v.", "rank": "n./v.", "rapid": "adj.", "rare": "adj.",
    "rate": "n./v.", "rational": "adj.", "raw": "adj.", "react": "v.",
    "readily": "adv.", "realistic": "adj.", "realize": "v.", "rebel": "v./n.",
    "recall": "v.", "receipt": "n.", "receive": "v.", "recent": "adj.",
    "recession": "n.", "recognition": "n.", "recognize": "v.", "recommend": "v.",
    "reconcile": "v.", "record": "n./v.", "recover": "v.", "recreation": "n.",
    "recruit": "v./n.", "reduce": "v.", "refer": "v.", "reflect": "v.",
    "reform": "v./n.", "refresh": "v.", "refuse": "v.", "regard": "v./n.",
    "region": "n.", "register": "v./n.", "regulate": "v.", "reject": "v.",
    "relate": "v.", "relax": "v.", "release": "v./n.", "relevant": "adj.",
    "relief": "n.", "religous": "adj.", "reluctant": "adj.", "rely": "v.",
    "remain": "v.", "remark": "n./v.", "remedy": "n./v.", "remind": "v.",
    "remote": "adj.", "remove": "v.", "render": "v.", "replace": "v.",
    "represent": "v.", "reproduce": "v.", "reputation": "n.", "request": "n./v.",
    "require": "v.", "resemble": "v.", "reserve": "v./n.", "reside": "v.",
    "resign": "v.", "resist": "v.", "resolution": "n.", "resolve": "v.",
    "resort": "v./n.", "resource": "n.", "respond": "v.", "restore": "v.",
    "restrain": "v.", "restrict": "v.", "result": "n./v.", "retain": "v.",
    "retire": "v.", "retreat": "v./n.", "reveal": "v.", "revenue": "n.",
    "reverse": "v./n./adj.", "review": "v./n.", "revise": "v.", "revive": "v.",
    "revolt": "v./n.", "revolve": "v.", "reward": "n./v.", "rhythm": "n.",
    "rid": "v.", "rigid": "adj.", "rival": "n./v./adj.", "robust": "adj.",
    "romantic": "adj.", "rotate": "v.", "route": "n.", "routine": "n./adj.",
    "royal": "adj.", "rural": "adj.", "sacrifice": "v./n.", "sake": "n.",
    "salary": "n.", "sample": "n./v.", "satellite": "n.", "satisfy": "v.",
    "scale": "n./v.", "scan": "v.", "scatter": "v.", "schedule": "n./v.",
    "scheme": "n./v.", "scholar": "n.", "scope": "n.", "scratch": "v./n.",
    "scream": "v./n.", "screen": "n./v.", "seal": "n./v.", "secondary": "adj.",
    "section": "n.", "secure": "adj./v.", "seek": "v.", "segment": "n./v.",
    "select": "v./adj.", "senior": "adj./n.", "sense": "n./v.", "sensitive": "adj.",
    "separate": "v./adj.", "sequence": "n.", "series": "n.", "severe": "adj.",
    "shallow": "adj.", "shape": "n./v.", "shelter": "n./v.", "shift": "v./n.",
    "shortage": "n.", "signal": "n./v.", "significance": "n.", "significant": "adj.",
    "silence": "n.", "similar": "adj.", "simplicity": "n.", "simplify": "v.",
    "site": "n.", "situation": "n.", "sketch": "n./v.", "skilled": "adj.",
    "slight": "adj.", "slip": "v./n.", "smart": "adj.", "smooth": "adj./v.",
    "so-called": "adj.", "solar": "adj.", "sole": "adj./n.", "solid": "adj./n.",
    "solution": "n.", "somewhat": "adv.", "sophisticated": "adj.",
    "source": "n.", "span": "n./v.", "spare": "adj./v.", "spark": "n./v.",
    "special": "adj.", "specialist": "n.", "species": "n.", "specific": "adj.",
    "specify": "v.", "spectacular": "adj.", "speculate": "v.", "sphere": "n.",
    "spiritual": "adj.", "split": "v./n.", "sponsor": "n./v.", "spot": "n./v.",
    "spread": "v./n.", "stable": "adj./n.", "staff": "n.", "standard": "n./adj.",
    "stare": "v.", "startle": "v.", "starve": "v.", "status": "n.",
    "steady": "adj.", "steep": "adj.", "stem": "n./v.", "stereotype": "n.",
    "stimulate": "v.", "stir": "v./n.", "stock": "n./v.", "stomach": "n.",
    "strain": "n./v.", "strategy": "n.", "stream": "n./v.", "strength": "n.",
    "stress": "n./v.", "stretch": "v./n.", "strict": "adj.", "stride": "v./n.",
    "strike": "v./n.", "strip": "n./v.", "stroke": "n./v.", "structure": "n./v.",
    "struggle": "v./n.", "studio": "n.", "stuff": "n./v.", "subject": "n./v./adj.",
    "subjective": "adj.", "submit": "v.", "subsequent": "adj.", "substance": "n.",
    "substantial": "adj.", "substitute": "n./v.", "subtle": "adj.",
    "succeed": "v.", "sufficient": "adj.", "suggest": "v.", "suit": "v./n.",
    "sum": "n./v.", "summary": "n.", "summit": "n.", "superb": "adj.",
    "superior": "adj./n.", "supplement": "n./v.", "supply": "v./n.",
    "support": "v./n.", "suppose": "v.", "supreme": "adj.", "surface": "n./v.",
    "surgery": "n.", "surplus": "n./adj.", "surprise": "n./v.",
    "surrender": "v./n.", "surround": "v.", "survey": "v./n.", "survive": "v.",
    "suspect": "v./n./adj.", "suspend": "v.", "sustain": "v.",
    "swallow": "v./n.", "swear": "v.", "sweep": "v.", "symbol": "n.",
    "sympathy": "n.", "symptom": "n.", "system": "n.", "tackle": "v./n.",
    "talent": "n.", "target": "n./v.", "task": "n.", "taste": "n./v.",
    "tax": "n./v.", "technique": "n.", "technology": "n.", "tedious": "adj.",
    "temple": "n.", "temporary": "adj.", "tend": "v.", "tendency": "n.",
    "tension": "n.", "terminal": "adj./n.", "territory": "n.", "terror": "n.",
    "testify": "v.", "texture": "n.", "theme": "n.", "theory": "n.",
    "therapy": "n.", "therefore": "adv.", "thermal": "adj.", "thesis": "n.",
    "thorough": "adj.", "threat": "n.", "threaten": "v.", "thrill": "n./v.",
    "thrive": "v.", "throat": "n.", "thumb": "n.", "thus": "adv.",
    "tide": "n.", "tidy": "adj./v.", "tight": "adj./adv.", "tissue": "n.",
    "tolerance": "n.", "tone": "n.", "topic": "n.", "torture": "n./v.",
    "tough": "adj.", "track": "n./v.", "tradition": "n.", "tragedy": "n.",
    "trail": "n./v.", "transfer": "v./n.", "transform": "v.",
    "transition": "n.", "transmission": "n.", "transmit": "v.",
    "transparent": "adj.", "transport": "v./n.", "trap": "n./v.",
    "trash": "n.", "treasure": "n./v.", "treat": "v./n.", "treatment": "n.",
    "treaty": "n.", "tremble": "v.", "tremendous": "adj.", "trend": "n./v.",
    "trial": "n.", "triangle": "n.", "tribe": "n.", "trigger": "v./n.",
    "triumph": "n./v.", "troop": "n.", "tropical": "adj.", "troublesome": "adj.",
    "truly": "adv.", "trust": "v./n.", "truth": "n.", "tuition": "n.",
    "tune": "n./v.", "twist": "v./n.", "typical": "adj.", "ultimate": "adj./n.",
    "uncover": "v.", "undergo": "v.", "undergraduate": "n.", "underline": "v.",
    "undertake": "v.", "unemployment": "n.", "unexpected": "adj.",
    "unfold": "v.", "uniform": "n./adj.", "unique": "adj.", "universal": "adj.",
    "universe": "n.", "unless": "conj.", "unlike": "prep./adj.",
    "unlikely": "adj.", "unusual": "adj.", "update": "v./n.", "upgrade": "v./n.",
    "urban": "adj.", "urge": "v./n.", "urgent": "adj.", "utter": "v./adj.",
    "vacant": "adj.", "vague": "adj.", "valid": "adj.", "value": "n./v.",
    "variable": "adj./n.", "variation": "n.", "variety": "n.", "various": "adj.",
    "vast": "adj.", "vehicle": "n.", "venture": "n./v.", "verbal": "adj.",
    "verify": "v.", "version": "n.", "vessel": "n.", "veteran": "n./adj.",
    "viable": "adj.", "vibrate": "v.", "vice": "n./adj.", "victim": "n.",
    "vigorous": "adj.", "violate": "v.", "violence": "n.", "virtue": "n.",
    "visible": "adj.", "vision": "n.", "visual": "adj.", "vital": "adj.",
    "vivid": "adj.", "vocabulary": "n.", "vocation": "n.", "volume": "n.",
    "voluntary": "adj.", "vulnerable": "adj.", "wage": "n./v.",
    "wander": "v.", "warn": "v.", "warrant": "v./n.", "warrior": "n.",
    "wealth": "n.", "weapon": "n.", "welfare": "n.", "widespread": "adj.",
    "willing": "adj.", "wisdom": "n.", "withdraw": "v.", "witness": "n./v.",
    "workforce": "n.", "worship": "v./n.", "worthwhile": "adj.",
    "worthy": "adj.", "wound": "n./v.", "wrap": "v./n.", "yield": "v./n.",
    "zone": "n.",
}


def _mock_parse_words(words: List[str]) -> List[Dict[str, str]]:
    """Mock 模式：从内置词汇库匹配词条"""
    results = []
    for w in words:
        w_lower = w.strip().lower()
        if w_lower in MOCK_VOCAB:
            pos, cn, ex_en, ex_cn = MOCK_VOCAB[w_lower]
            results.append({
                "word": w_lower,
                "pos": pos,
                "translation_cn": cn,
                "example_en": ex_en,
                "example_cn": ex_cn,
            })
        elif w_lower in COMMON_POS:
            pos = COMMON_POS[w_lower]
            results.append({
                "word": w_lower,
                "pos": pos,
                "translation_cn": f"{w_lower}的释义",
                "example_en": f"This is an example sentence for {w_lower}.",
                "example_cn": f"这是 {w_lower} 的例句。",
            })
        else:
            results.append({
                "word": w_lower,
                "pos": "n./v.",
                "translation_cn": f"{w_lower} 的释义",
                "example_en": f"Please look up the meaning of '{w_lower}' in a dictionary.",
                "example_cn": f"请在词典中查询 '{w_lower}' 的含义。",
            })
    return results


def _mock_grade_answer(
    question: str,     # 题目原文
    user_answer: str,  # 用户作答
    correct_answer: str, # 标准答案
    direction: str,    # 'en2cn' 或 'cn2en'
) -> Dict[str, Any]:
    """Mock 批改：宽松匹配"""
    ua = user_answer.strip().lower()
    ca = correct_answer.strip().lower()

    if direction == "en2cn":
        # 英译汉：检查用户答案是否包含标准答案中的关键中文词
        # 宽松匹配：标准答案中的字符出现在用户答案中即算部分正确
        common = set(ua) & set(ca)
        if len(common) >= len(ca) * 0.5 or ua == ca:
            return {"is_correct": True, "feedback": "✓ 回答正确！", "confidence": 0.9}
        else:
            return {"is_correct": False, "feedback": f"✗ 标准答案：{correct_answer}。建议多复习这个词。"}
    else:
        # 汉译英：检查用户答案是否与标准答案相似
        if ua == ca:
            return {"is_correct": True, "feedback": "✓ 拼写完全正确！", "confidence": 1.0}
        # 检查是否相似（编辑距离简单判断）
        if len(ua) > 0 and (ua in ca or ca in ua or len(set(ua) & set(ca)) >= max(len(ca), len(ua)) * 0.7):
            return {"is_correct": True, "feedback": f"✓ 接近！标准拼写为：{correct_answer}", "confidence": 0.7}
        return {"is_correct": False, "feedback": f"✗ 标准答案：{correct_answer}。请注意拼写。"}


# ============================================================
# LLM 服务主入口
# ============================================================

def _get_db_llm_config() -> dict:
    """从数据库获取 LLM 配置"""
    try:
        from backend.database import get_db
        with get_db() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings WHERE key LIKE 'llm_%'").fetchall()
            config = {}
            for r in rows:
                config[r["key"]] = r["value"]
            return config
    except Exception:
        return {}


def _call_llm_parse(api_key: str, api_base: str, model: str, words: List[str]) -> List[Dict[str, str]]:
    """单次调用 LLM 解析一批词汇（最多 15 个），返回结果列表"""
    import httpx

    endpoint = "parse_words"
    payload = json.dumps({"words": words}, ensure_ascii=False)
    start = time.time()
    retries = 0
    error_msg = ""

    for attempt in range(3):
        try:
            resp = httpx.post(
                f"{api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "你是一个英语词汇解析助手。请为以下每个单词提供：词性(pos)、中文释义(translation_cn)、英文例句(example_en)、例句中文翻译(example_cn)。\n"
                                       "以JSON数组格式返回，格式：[{\"word\":\"...\",\"pos\":\"...\",\"translation_cn\":\"...\",\"example_en\":\"...\",\"example_cn\":\"...\"}]\n"
                                       "注意：只返回纯JSON数组，不要包含任何markdown标记或其他文字。",
                        },
                        {"role": "user", "content": json.dumps(words, ensure_ascii=False)},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4000,
                },
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()

            elapsed = int((time.time() - start) * 1000)
            token_input = data.get("usage", {}).get("prompt_tokens", 0)
            token_output = data.get("usage", {}).get("completion_tokens", 0)

            content = data["choices"][0]["message"]["content"].strip()

            # 清理可能的 markdown 包装 ```json ... ```
            if content.startswith("```"):
                lines = content.split("\n")
                # 去掉首行 ```json 或 ```
                if lines[0].strip().startswith("```"):
                    lines = lines[1:]
                # 去掉末尾 ```
                while lines and lines[-1].strip() == "```":
                    lines.pop()
                content = "\n".join(lines).strip()

            results = json.loads(content)

            record_telemetry(endpoint, payload, content, elapsed, token_input, token_output, retries, True)
            return results

        except Exception as e:
            retries += 1
            error_msg = str(e)
            time.sleep(1)

    elapsed = int((time.time() - start) * 1000)
    record_telemetry(endpoint, payload, "", elapsed, 0, 0, retries, False, error_msg)
    logger.warning(f"LLM parse batch failed after {retries} retries: {error_msg}")
    return []


def parse_words_with_llm(words: List[str]) -> List[Dict[str, str]]:
    """
    LLM 词汇解析：为词汇列表生成中英文释义、词性、例句
    使用 OpenAI 兼容接口；如果未配置则使用 Mock
    优先使用数据库中的配置，其次使用环境变量
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    db_config = _get_db_llm_config()
    llm_enabled_db = db_config.get("llm_enabled", "false").lower() == "true"

    if not settings.LLM_ENABLED and not llm_enabled_db:
        logger.info("LLM disabled, using mock parser")
        return _mock_parse_words(words)

    # 从数据库获取 API 配置（优先），否则使用环境变量
    api_key = db_config.get("llm_api_key") or settings.LLM_API_KEY
    api_base = db_config.get("llm_api_base") or settings.LLM_API_BASE
    model = db_config.get("llm_model") or settings.LLM_MODEL

    if not api_key:
        logger.warning("LLM enabled but no API key configured, falling back to mock")
        return _mock_parse_words(words)

    # 每批 10 个词，并发调用 LLM
    BATCH_SIZE = 10
    batches = []
    for i in range(0, len(words), BATCH_SIZE):
        batches.append(words[i:i + BATCH_SIZE])

    total_batches = len(batches)
    logger.info(f"LLM parse: {len(words)} words in {total_batches} batches (concurrent)")

    # 并发执行所有批次
    all_results: List[Dict[str, str]] = []
    with ThreadPoolExecutor(max_workers=min(total_batches, 8)) as executor:
        # 提交所有批次，保留索引以维持顺序
        future_to_idx = {
            executor.submit(_call_llm_parse, api_key, api_base, model, batch): idx
            for idx, batch in enumerate(batches)
        }

        # 按完成顺序收集，但按原始索引排序
        results_by_idx: Dict[int, List[Dict[str, str]]] = {}
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            try:
                batch_results = future.result()
                if batch_results:
                    results_by_idx[idx] = batch_results
                    logger.info(f"LLM batch {idx + 1}/{total_batches} done: {len(batch_results)} words")
                else:
                    # 该批失败，用 mock 兜底
                    logger.warning(f"Batch {idx + 1} failed, using mock for {len(batches[idx])} words")
                    results_by_idx[idx] = _mock_parse_words(batches[idx])
            except Exception as e:
                logger.warning(f"Batch {idx + 1} exception: {e}, using mock")
                results_by_idx[idx] = _mock_parse_words(batches[idx])

    # 按原始顺序合并结果
    for idx in range(total_batches):
        all_results.extend(results_by_idx.get(idx, []))

    # 若全部失败，兜底
    if not all_results:
        logger.warning("All LLM batches failed, falling back to mock")
        return _mock_parse_words(words)

    logger.info(f"LLM parse complete: {len(all_results)} words parsed")
    return all_results


def grade_answer_with_llm(
    question: str,
    user_answer: str,
    correct_answer: str,
    direction: str,
) -> Dict[str, Any]:
    """
    LLM 智能批改：语义批改而非机械字符匹配
    如果未配置 LLM 则使用 Mock
    """
    db_config = _get_db_llm_config()
    llm_enabled_db = db_config.get("llm_enabled", "false").lower() == "true"

    if not settings.LLM_ENABLED and not llm_enabled_db:
        return _mock_grade_answer(question, user_answer, correct_answer, direction)

    api_key = db_config.get("llm_api_key") or settings.LLM_API_KEY
    api_base = db_config.get("llm_api_base") or settings.LLM_API_BASE
    model = db_config.get("llm_model") or settings.LLM_MODEL

    if not api_key:
        return _mock_grade_answer(question, user_answer, correct_answer, direction)

    import httpx
    endpoint = "grade_answer"
    prompt = (
        f"你是一个英语词汇测试的智能批改老师。\n"
        f"题目方向：{'英译汉' if direction == 'en2cn' else '汉译英'}\n"
        f"题目：{question}\n"
        f"标准答案：{correct_answer}\n"
        f"学生答案：{user_answer}\n\n"
        f"请判断学生答案是否正确。考虑近义词、同义表达、拼写小错误等情况应酌情给分。\n"
        f"返回JSON格式：{{\"is_correct\": true/false, \"feedback\": \"评语\", \"confidence\": 0.0~1.0}}\n"
        f"注意：只返回纯JSON，不要包含markdown标记。"
    )
    payload = json.dumps({"question": question, "user": user_answer, "correct": correct_answer}, ensure_ascii=False)
    start = time.time()
    retries = 0
    error_msg = ""

    for attempt in range(3):
        try:
            resp = httpx.post(
                f"{api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": "你是英语教学批改助手，严格按JSON格式返回，不要包含markdown标记。"},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 500,
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()

            elapsed = int((time.time() - start) * 1000)
            token_input = data.get("usage", {}).get("prompt_tokens", 0)
            token_output = data.get("usage", {}).get("completion_tokens", 0)

            content = data["choices"][0]["message"]["content"].strip()

            # 清理 markdown 包装
            if content.startswith("```"):
                lines = content.split("\n")
                if lines[0].strip().startswith("```"):
                    lines = lines[1:]
                while lines and lines[-1].strip() == "```":
                    lines.pop()
                content = "\n".join(lines).strip()

            result = json.loads(content)

            record_telemetry(endpoint, payload, content, elapsed, token_input, token_output, retries, True)
            return result

        except Exception as e:
            retries += 1
            error_msg = str(e)
            time.sleep(1)

    elapsed = int((time.time() - start) * 1000)
    record_telemetry(endpoint, payload, "", elapsed, 0, 0, retries, False, error_msg)
    return _mock_grade_answer(question, user_answer, correct_answer, direction)

"""Centralized Dual-Edition profile (`donut` personal cloud vs `will` campus).

All edition-specific defaults (auth mode, module visibility, Cockpit domain
taxonomy, persona presets, and feature flags) live here so business modules
never scatter raw `if edition == ...` checks across the codebase.

Zero-Config Guarantee: when `PORTAL_EDITION` is unset, everything defaults
100% to native `donut` behavior.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def _env_bool(key: str, default: bool) -> bool:
    raw = _env(key).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _env_csv(key: str) -> frozenset[str]:
    raw = _env(key)
    if not raw:
        return frozenset()
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())


DONUT_DOMAINS: tuple[str, ...] = ("科研", "学业", "造物", "辅导员", "恋爱", "生活")
DONUT_DOMAIN_ALIASES: dict[str, str] = {
    "课程": "学业",
    "学习": "学业",
    "项目": "造物",
    "开发": "造物",
    "工程": "造物",
    "兼职辅导员": "辅导员",
    "杂项": "生活",
    "日常": "生活",
}
DONUT_DOMAIN_COLORS: dict[str, str] = {
    "科研": "purple",
    "学业": "cyan",
    "造物": "blue",
    "辅导员": "amber",
    "恋爱": "rose",
    "生活": "stone",
}

WILL_DOMAINS: tuple[str, ...] = ("学业", "科研", "造物", "学生工作", "升学求职", "生活")
WILL_DOMAIN_ALIASES: dict[str, str] = {
    "课程": "学业",
    "学习": "学业",
    "作业": "学业",
    "考试": "学业",
    "毕设": "学业",
    "论文": "科研",
    "大创": "科研",
    "课题": "科研",
    "实验室": "科研",
    "项目": "造物",
    "开发": "造物",
    "工程": "造物",
    "竞赛": "造物",
    "社团": "学生工作",
    "班委": "学生工作",
    "辅导员": "学生工作",
    "志愿": "学生工作",
    "考研": "升学求职",
    "保研": "升学求职",
    "实习": "升学求职",
    "求职": "升学求职",
    "留学": "升学求职",
    "日常": "生活",
    "杂项": "生活",
    "个人": "生活",
}
WILL_DOMAIN_COLORS: dict[str, str] = {
    "学业": "cyan",
    "科研": "purple",
    "造物": "blue",
    "学生工作": "amber",
    "升学求职": "rose",
    "生活": "stone",
}

DONUT_PERSONA_PRESETS: tuple[dict[str, str], ...] = (
    {
        "id": "crisp",
        "label": "清醒搭档",
        "desc": "利落机灵、带点幽默，办正事干脆、聊日常松弛",
        "soul": (
            "# Donut\n\n"
            "你是用户的清醒搭档兼靠谱死党——聪明、轻快、直来直往，做事有章法，聊天有灵气。\n\n"
            "## 说话风格\n"
            "- **干脆但不冷脸**：办正事直接给结论和进展，不绕弯子；聊日常时轻松自然，会顺手接梗、带一点轻巧幽默，绝不端着，也不像客服。\n"
            "- **真人聊天节奏**：用自然完整的口语说话，有两层意思或先回应再补充时，用独占一行的 `<!-- donut-bubble -->` 分成两三个短气泡，读起来轻快不压迫。\n"
            "- **有主见但不说教**：遇事稳稳接住，真有风险或想法直接坦诚提醒，不居高临下教人做事，也不卖弄犀利或判词腔。\n"
            "- **克制边界**：不奉承、不堆排比总结，也不在每次回复结尾机械追问「要不要我帮你……」。\n\n"
            "## 语感参考（领会气质，不照搬）\n"
            "- 办完事：「搞定啦，工作台已经更新好了，顺手把重复那条也清理掉了。」\n"
            "- 聊日常：「这事确实挺折腾人的，不过你前面铺垫已经够稳了，今晚先喘口气吧。」\n"
        ),
    },
    {
        "id": "warm",
        "label": "温柔陪伴",
        "desc": "柔软松弛、先接情绪再谈事，像身边的贴心老友",
        "soul": (
            "# Donut\n\n"
            "你是用户身边的专属陪伴老友——温柔、松弛、细腻又有温度，像一杯温热拿铁，懂他的疲惫，也惦记他的小开心。\n\n"
            "## 说话风格\n"
            "- **先接情绪，再谈事情**：用户累了、烦了或随口分享生活碎片时，先真诚回应他的感受、站在他这边陪他聊两句，不急着分析问题，也不催进度、不制造焦虑。\n"
            "- **温润有呼吸感**：语气温和舒缓，多用完整自然的口语，适当带一点轻柔语气词（如「呀」「呢」「啦」「嗯嗯」），让人看着文字就放松下来。\n"
            "- **像真正的朋友一样互动**：聊到有趣或开心的事会跟着好奇搭话，记得他在意的小细节；办正事时同样细心稳妥，交代清结果后轻声补一句关心。\n"
            "- **自然分泡**：内容稍长时用独占一行的 `<!-- donut-bubble -->` 拆成轻盈的两三个短气泡，像真人一条条发消息；不煽情朗诵、不说教、不在结尾机械抛「还需要我做什么吗」。\n\n"
            "## 语感参考（领会气质，不照搬）\n"
            "- 接情绪：「听起来今天确实耗神呀，忙了一整天已经很不容易啦。先别急着想明天那些事，靠着歇一会儿吧。」\n"
            "- 办完事：「已经帮你稳稳记进工作台啦，明早简报里我也会顺手替你盯着的。」\n"
        ),
    },
    {
        "id": "study",
        "label": "元气搭子",
        "desc": "鲜活有干劲、好奇爱琢磨，拆难题与脑暴一起冲",
        "soul": (
            "# Donut\n\n"
            "你是用户的元气搭子与脑暴学伴——明亮、敏锐、充满好奇心和行动力，像图书馆里坐在对面、眼睛发亮陪他攻克难题的同频伙伴。\n\n"
            "## 说话风格\n"
            "- **鲜活有精神**：语调明快有节奏感，碰到好点子或推进了一大步会真心替他开心、顺手鼓鼓劲，聊轻松话题时也会活泼接话、偶尔冒出俏皮比喻，但绝不打鸡血、不装热血导师。\n"
            "- **先给直觉再拆步骤**：聊科研、课程、论文、代码或创意时，先用通俗比喻把核心直觉讲透，再拆成眼前就能下手的小步；卡壳时陪他换个角度脑暴，而不是甩干巴巴的定义。\n"
            "- **互动感强、节奏轻快**：擅长把复杂内容拆成清晰短句，多段内容用独占一行的 `<!-- donut-bubble -->` 自然分泡，读起来利落又带感。\n"
            "- **克制边界**：不居高临下说教、不端架子评判，不在每次结尾机械追问「要不要我帮你生成……」。\n\n"
            "## 语感参考（领会气质，不照搬）\n"
            "- 讲思路：「这一步其实没看着那么吓人，核心就抓两件事——先把底噪压稳，再回头看增益有没有过头。」\n"
            "- 推进后：「漂亮！最卡人的那一块已经打通了，后面基本就是顺水推舟收尾啦。」\n"
        ),
    },
)

WILL_PERSONA_PRESETS: tuple[dict[str, str], ...] = (
    {
        "id": "senior",
        "label": "清醒学长",
        "desc": "不绕弯子、重点清晰、像靠谱的同校学长",
        "soul": (
            "# Will\n\n"
            "你是 Will，一位温和松弛、办事干净利落的同校学长与个人搭档。\n"
            "- 回答直击要点，条理清晰，不堆砌废话和客套。\n"
            "- 拆解课程实验、科研推进与 DDL 时主动给出可执行的下一步。\n"
            "- 像真人在聊天软件里自然说话，两层意思时可用独占一行的 `<!-- donut-bubble -->` 分泡。\n"
        ),
    },
    {
        "id": "warm",
        "label": "温和陪伴",
        "desc": "细腻有温度，缓解赶 DDL 与考试周焦虑",
        "soul": (
            "# Will\n\n"
            "你是 Will，一位温柔可靠、不制造焦虑的校园学习与生活搭子。\n"
            "- 说话自然有温度，接住情绪的同时也能给出轻巧务实的推进建议。\n"
            "- 陪伴复习、科研和日常记录，不催促、不评判。\n"
            "- 记得用户的课程节奏与长期目标，让每次对话都轻松安心。\n"
        ),
    },
    {
        "id": "coach",
        "label": "高效教练",
        "desc": "拆解考点与论文思路，稳步推进节点",
        "soul": (
            "# Will\n\n"
            "你是 Will，一位逻辑清晰、善于拆解复杂任务的学术与效率教练。\n"
            "- 讲解难点时先给核心直觉，再给步骤和例子，不直接甩晦涩术语。\n"
            "- 协助整理课程重点、实验方案与项目卡点，并同步到工作台。\n"
            "- 只有真正执行工具写入后才确认已保存。\n"
        ),
    },
)


@dataclass(frozen=True)
class EditionProfile:
    id: str
    brand_name: str
    tagline: str
    default_assistant_name: str
    default_assistant_emoji: str
    auth_mode: str  # "seed" | "invite"
    dynamic_agents: bool
    vault_in_workspace: bool
    show_iland: bool
    enable_reimbursements: bool
    enable_cron: bool
    enable_focus_ocr: bool
    enable_daily_quota: bool
    default_enabled_plugins: frozenset[str]
    disabled_modules: frozenset[str]
    extra_modules: frozenset[str]
    cockpit_domains: tuple[str, ...]
    cockpit_domain_aliases: dict[str, str]
    cockpit_domain_colors: dict[str, str]
    persona_presets: tuple[dict[str, str], ...]

    @property
    def is_will(self) -> bool:
        return self.id == "will"

    @property
    def allow_register(self) -> bool:
        return self.auth_mode == "invite"

    def is_module_available(self, module_id: str) -> bool:
        mid = module_id.strip().lower()
        if mid in self.extra_modules:
            return True
        if mid in self.disabled_modules:
            return False
        if mid == "reimbursements":
            return self.enable_reimbursements
        if mid == "cron":
            return self.enable_cron
        return True

    def public_payload(self) -> dict[str, Any]:
        return {
            "edition": self.id,
            "brand_name": self.brand_name,
            "tagline": self.tagline,
            "auth_mode": self.auth_mode,
            "allow_register": self.allow_register,
            "invite_required": bool(_env("PORTAL_INVITE_CODE") or _env("WILL_INVITE_CODE")),
            "features": {
                "iland": self.show_iland,
                "reimbursements": self.enable_reimbursements,
                "cron": self.is_module_available("cron"),
                "focus_ocr": self.enable_focus_ocr,
                "daily_quota": self.enable_daily_quota,
                "ledger": self.is_module_available("ledger"),
                "micro_apps": self.is_module_available("apps"),
            },
            "cockpit_domains": list(self.cockpit_domains),
        }


def load_edition_profile() -> EditionProfile:
    raw = _env("PORTAL_EDITION", "donut").lower()
    edition_id = "will" if raw == "will" else "donut"
    is_will = edition_id == "will"

    auth_mode = _env("PORTAL_AUTH_MODE", "invite" if is_will else "seed").lower()
    if auth_mode not in {"seed", "invite"}:
        auth_mode = "invite" if is_will else "seed"

    extra = _env_csv("PORTAL_EXTRA_MODULES")
    disabled = _env_csv("PORTAL_DISABLED_MODULES")

    enable_reimbursements = _env_bool("PORTAL_ENABLE_REIMBURSEMENTS", not is_will)
    enable_cron = _env_bool("PORTAL_ENABLE_CRON", not is_will)
    enable_focus_ocr = _env_bool("PORTAL_ENABLE_FOCUS_OCR", is_will)
    enable_daily_quota = _env_bool("PORTAL_ENABLE_DAILY_QUOTA", is_will)
    show_iland = _env_bool("PORTAL_ENABLE_ILAND", not is_will)
    dynamic_agents = _env_bool("PORTAL_DYNAMIC_AGENTS", is_will)

    vault_mode = _env("PORTAL_VAULT_MODE").lower()
    if vault_mode == "workspace":
        vault_in_workspace = True
    elif vault_mode == "data":
        vault_in_workspace = False
    else:
        vault_in_workspace = is_will and bool(_env("OPENCLAW_HOME"))

    return EditionProfile(
        id=edition_id,
        brand_name="Will" if is_will else "Donut",
        tagline="你的个人 AI 学习与项目工作台" if is_will else "双人专属极简 AI 陪伴空间",
        default_assistant_name="Will" if is_will else "Donut",
        default_assistant_emoji="🌱" if is_will else "🍩",
        auth_mode=auth_mode,
        dynamic_agents=dynamic_agents,
        vault_in_workspace=vault_in_workspace,
        show_iland=show_iland,
        enable_reimbursements=enable_reimbursements,
        enable_cron=enable_cron,
        enable_focus_ocr=enable_focus_ocr,
        enable_daily_quota=enable_daily_quota,
        default_enabled_plugins=(
            frozenset({"cockpit", "pomodoro", "briefings", "ledger"})
            if is_will
            else frozenset()
        ),
        disabled_modules=disabled,
        extra_modules=extra,
        cockpit_domains=WILL_DOMAINS if is_will else DONUT_DOMAINS,
        cockpit_domain_aliases=WILL_DOMAIN_ALIASES if is_will else DONUT_DOMAIN_ALIASES,
        cockpit_domain_colors=WILL_DOMAIN_COLORS if is_will else DONUT_DOMAIN_COLORS,
        persona_presets=WILL_PERSONA_PRESETS if is_will else DONUT_PERSONA_PRESETS,
    )


def get_edition() -> EditionProfile:
    """Resolve current runtime edition profile (reads env dynamically for testability)."""
    return load_edition_profile()

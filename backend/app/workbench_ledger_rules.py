"""Deterministic 0-token classification, income/expense detection, and field rules for 随手记账.

Pure stdlib & fully offline. Rules are ordered by specificity (first match wins),
so e.g. `AA火锅` -> `人情` rather than `餐饮`, and `洗衣液 京东` -> `日用` rather than `购物`.
"""
from __future__ import annotations

import re
from typing import Any

ENTRY_TYPES = ("expense", "income")

EXPENSE_CATEGORIES = (
    "餐饮", "饮品零食", "交通", "购物", "日用", "娱乐",
    "学习", "订阅", "医疗", "居住", "人情", "其他",
)
INCOME_CATEGORIES = (
    "工资", "奖金", "兼职", "报销", "红包转账", "退款返现",
    "理财收益", "二手闲置", "其他收入",
)
# Backward-compatible alias for expense categories + unified set
CATEGORIES = EXPENSE_CATEGORIES
ALL_CATEGORIES = EXPENSE_CATEGORIES + INCOME_CATEGORIES
PAYMENT_METHODS = ("微信", "支付宝", "银行卡", "现金", "其他")

# --- PII stripping regexes --------------------------------------------------
_PII_RE = re.compile(
    r"\d{12,}|(?<!\d)1[3-9]\d{9}(?!\d)|[（(]?\s*尾\s*号\s*\(?\d{4}\s*[)）]?|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
)
_CARD_TAIL_RE = re.compile(r"[（(]\s*\d{4}\s*[)）]")
_ADDRESS_RE = re.compile(
    r"[^\s，,；;。]{0,15}(?:路|街|巷|弄|大道)\d+号[^\s，,；;。]*|\d+号\d*(?:室|楼|栋|单元|座)[^\s，,；;。]*"
)
_ADDRESS_LABEL_RE = re.compile(r"(?:收货|配送|收件|详细)?地址[:：]")
_WS_RE = re.compile(r"\s+")


def tidy_text(text: Any) -> str:
    """Normalize whitespace and trim decorative punctuation (keeps leading `-`/`+` signs)."""
    return _WS_RE.sub(" ", str(text or "")).strip(" \t:：,，;；.。·|").rstrip("-—")


def strip_pii(text: Any) -> str:
    """Mask order/transaction IDs, phone numbers, card tails, e-mails and address fragments."""
    out: list[str] = []
    for line in str(text or "").splitlines():
        line = _ADDRESS_LABEL_RE.split(line)[0]
        line = tidy_text(_CARD_TAIL_RE.sub(" ", _PII_RE.sub(" ", _ADDRESS_RE.sub(" ", line))))
        if line:
            out.append(line)
    return "\n".join(out)


def _compile_rules(spec: tuple[tuple[str, str], ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    return tuple((name, re.compile(pattern, re.IGNORECASE)) for name, pattern in spec)


# --- Expense classification rules (first match wins) ------------------------
EXPENSE_RULES = _compile_rules((
    ("饮品零食",
     r"瑞幸|星巴克|喜茶|霸王茶姬|奈雪|蜜雪冰城|蜜雪|茶百道|古茗|茶颜悦色|沪上阿姨|库迪|一点点|CoCo"
     r"|书亦|益禾堂|柠季|LINLEE|Manner|M\s?Stand|皮爷|Peet'?s|Tims|挪瓦|幸运咖|茉酸奶|爷爷不泡茶|茶理宜世"
     r"|东方树叶|农夫山泉|元气森林|三得利|康师傅|统一|怡宝|百岁山|脉动|红牛|东鹏|战马|王老吉|加多宝"
     r"|维他奶?|旺仔|椰树|茶π|茶派|冰红茶|绿茶|乌龙茶|茉莉花茶|气泡水|苏打水|矿泉水|纯净水|果汁|电解质水|宝矿力|尖叫|外星人"
     r"|酸奶|牛奶|鲜奶|蒙牛|伊利|光明|安慕希|纯甄|养乐多|乳酸菌|可乐|雪碧|芬达|七喜|百事|美年达|饮料"
     r"|奶茶|咖啡|拿铁|美式|澳白|摩卡|果茶|茶饮|甜品|蛋糕|面包|烘焙|蛋挞|泡芙|甜甜圈|可颂|吐司|三明治"
     r"|零食|薄荷糖|口香糖|炫迈|益达|绿箭|荷氏|润喉糖|糖果|巧克力|德芙|费列罗|饼干|薯片|乐事|旺旺|辣条|卫龙"
     r"|坚果|三只松鼠|良品铺子|百草味|来伊份|盐津铺子|鸭脖|绝味|周黑鸭|煌上煌|卤味|凤爪|牛肉干|猪肉脯"
     r"|果冻|布丁|话梅|蜜饯|瓜子|花生|爆米花|烤肠|淀粉肠|关东煮|冰淇淋|雪糕|冰棍|哈根达斯"),
    ("交通",
     r"滴滴|打车|打的|出租车|的士|网约车|快车|专车|拼车|顺风车|哈啰|嘀嗒|T3|曹操出行|享道|如祺|花小猪|高德"
     r"|地铁|轻轨|公交|巴士|公交卡|交通卡|羊城通|一卡通|乘车码|高铁|动车|火车|12306|铁路"
     r"|机票|航班|航空|机场|国航|东航|南航|海航|春秋|吉祥|携程|去哪儿|飞猪|同程"
     r"|加油|油费|92号|95号|中石化|中石油|壳牌|充电桩|特来电|星星充电|小桔充电"
     r"|停车|过路费|高速费|ETC|单车|青桔|骑行|电动车充电|租车|神州租车|一嗨|洗车|保养|修车|车险|轮渡|船票|客运|大巴|磁悬浮"),
    ("订阅",
     r"订阅|续费|月卡|季卡|年卡|会员|VIP|谷歌|Google|Gemini|YouTube|ChatGPT|OpenAI|Claude|Anthropic"
     r"|Cursor|GitHub|Copilot|Windsurf|Notion|Figma|Linear|Vercel|Cloudflare|AWS|GCP|Azure"
     r"|阿里云|腾讯云|华为云|VPS|服务器|域名|云服务|iCloud|Apple\s?One|Apple\s?Music|App\s?Store|苹果订阅"
     r"|Spotify|Netflix|Disney|B站大会员|大会员|爱奇艺|腾讯视频|优酷|芒果TV|网易云音乐|QQ音乐|酷狗|喜马拉雅"
     r"|百度网盘|阿里云盘|夸克网盘|115网盘|WPS|Office\s?365|Adobe|梯子|机场|VPN|代理|节点|API|Token|算力"),
    ("医疗",
     r"医院|药房|药店|诊所|社康|卫生院|体检|看病|门诊|急诊|住院|挂号|买药|拿药|吃药|医药|中药|西药"
     r"|感冒药|布洛芬|维生素|保健品|益生菌|牙科|口腔|洗牙|补牙|拔牙|正畸|眼科|验光|疫苗|打针"
     r"|推拿|理疗|针灸|心理咨询|医保|医美|皮肤科|老百姓大药房|益丰|大参林|海王星辰|叮当快药|京东健康|阿里健康"),
    ("居住",
     r"房租|租金|合租|押金|中介费|房贷|物业|水电|电费|水费|燃气|煤气|暖气|供暖|取暖|宽带|网费"
     r"|话费|手机费|通信|流量包|中国移动|中国联通|中国电信|广电|保洁|家政|维修|通下水道|换锁|搬家|货拉拉|蓝犀牛"),
    ("娱乐",
     r"电影|影院|影城|淘票票|猫眼|游戏|氪金|Steam|Switch|任天堂|PS5|PlayStation|Xbox|Epic|王者|原神|崩铁|米哈游"
     r"|KTV|唱K|酒吧|Livehouse|演唱会|音乐节|话剧|脱口秀|展览|美术馆|博物馆|门票|景点|景区"
     r"|乐园|迪士尼|环球影城|欢乐谷|动物园|游乐|旅游|旅行|酒店|宾馆|民宿|青旅|华住|全季|亚朵|如家|汉庭|希尔顿|万豪"
     r"|网吧|网咖|台球|保龄球|密室|剧本杀|桌游|抓娃娃|盲盒|泡泡玛特|手办|谷子|周边|拍照|摄影|写真"
     r"|露营|钓鱼|滑雪|温泉|泡澡|洗浴|足疗|SPA|健身|私教|游泳|羽毛球|网球|篮球|乒乓球|攀岩|瑜伽|普拉提|球场|订场|演出|视频|音乐"),
    ("学习",
     r"书店|买书|图书|书籍|教材|教辅|参考书|专业书|当当|多抓鱼|孔夫子|微信读书|Kindle"
     r"|课程|网课|培训|辅导|考试|报名费|考证|学费|学杂费|资料费|打印|复印|装订|扫描"
     r"|文具|中性笔|笔记本|草稿纸|文件夹|论文|查重|知网|万方|降重|润色|翻译"
     r"|得到|知乎|学堂|慕课|极客时间|考研|考公|雅思|托福|GRE|四六级|驾校|驾照|补考"),
    ("人情",
     r"红包|礼物|送礼|礼品|\bAA\b|AA制|AA(?=\S)|平摊|请客|份子|随礼|礼金|结婚礼|满月酒"
     r"|生日|纪念日|情人节|七夕|520|鲜花|花店|买花|花束|孝敬|给爸妈|给父母|给家里|借给|代付|捐款|公益"),
    ("日用",
     r"超市|便利店|屈臣氏|名创优品|全家|罗森|美宜佳|7-?11|7-Eleven|便利蜂|喜士多|十足"
     r"|山姆|盒马|大润发|永辉|沃尔玛|物美|华润万家|胖东来|奥乐齐|ALDI|开市客|Costco|叮咚|朴朴|小象超市|美团买菜|多多买菜"
     r"|菜市场|买菜|果蔬|生鲜|水果|苹果|香蕉|草莓|车厘子|西瓜|橘子|橙子|葡萄|蓝莓|百果园|鲜丰水果"
     r"|日用|湿巾|酒精湿巾|棉柔巾|洗脸巾|抽纸|卷纸|手帕纸|纸巾|卫生纸|卫生巾|护垫|棉签|化妆棉"
     r"|洗发水|护发素|沐浴露|香皂|洗手液|牙膏|牙刷|刷头|牙线|漱口水|洗面奶|洁面|护手霜|润唇膏|唇膏|身体乳|防晒"
     r"|消毒液|酒精|洗洁精|洗衣液|洗衣凝珠|柔顺剂|垃圾袋|保鲜膜|保鲜袋|衣架|拖把|扫把|抹布|粘毛器|收纳"
     r"|雨伞|电池|充电线|数据线|插排|插线板|拖线板|理发|剪发|剪头发|洗剪吹|干洗|洗衣|开锁|配钥匙|五金|母婴"),
    ("购物",
     r"淘宝|天猫|京东|拼多多|唯品会|得物|小红书|抖音|快手|1688|亚马逊|Amazon|闲鱼"
     r"|小米|华为|Apple\s?Store|OPPO|vivo|联想|戴尔|华硕|罗技|索尼|大疆"
     r"|优衣库|ZARA|HM|UR|无印|MUJI|宜家|IKEA|迪卡侬|耐克|Nike|阿迪|Adidas|安踏|李宁|lululemon|波司登"
     r"|衣服|上衣|裤子|裙子|外套|羽绒服|卫衣|T恤|衬衫|内衣|袜子|鞋子|运动鞋|皮鞋|拖鞋|包包|背包|行李箱|帽子|围巾|眼镜|配镜|手表|首饰|项链|耳环|戒指"
     r"|美妆|护肤|化妆品|口红|粉底|面霜|精华|面膜|眼霜|卸妆|香水"
     r"|数码|手机|电脑|平板|iPad|耳机|键盘|鼠标|显示器|充电宝|手机壳|贴膜|钢化膜|电器|家电|家具|家纺|床单|被套|枕头"
     r"|快递|邮费|运费|顺丰|中通|圆通|申通|韵达|极兔|EMS|菜鸟|驿站"),
    ("餐饮",
     r"餐厅|饭店|小吃|面馆|火锅|烧烤|外卖|美团|饿了么|早饭|早餐|中饭|中餐|午饭|午餐|晚饭|晚餐|夜宵|宵夜|干饭|聚餐|加餐"
     r"|盒饭|快餐|简餐|便当|盖饭|盖浇饭|炒饭|拌饭|煲仔饭|黄焖鸡|麻辣烫|麻辣香锅|冒菜|米线|螺蛳粉|酸辣粉|米粉|河粉|肠粉"
     r"|牛肉面|拉面|刀削面|炸酱面|热干面|小面|拌面|乌冬面|意面|饺子|水饺|馄饨|云吞|包子|馒头|煎饼|手抓饼|肉夹馍|凉皮|油条|豆浆|胡辣汤|生煎|锅贴|烧麦|烤冷面"
     r"|炸鸡|汉堡|披萨|牛排|烤肉|烤鱼|串串|钵钵鸡|小龙虾|日料|寿司|刺身|韩料|部队锅|川菜|湘菜|粤菜|东北菜|本帮菜|西北菜|茶餐厅|轻食|沙拉"
     r"|麦当劳|肯德基|必胜客|海底捞|西贝|太二|外婆家|费大厨|萨莉亚|塔斯汀|华莱士|德克士|汉堡王|赛百味|达美乐|吉野家|食其家|和府捞面|遇见小面|老乡鸡|乡村基|大米先生|真功夫|永和大王|杨国福|张亮|沙县|猪脚饭|木桶饭"
     r"|食堂|饭堂|餐费|伙食|厨房|饭|餐|粥|粉|厨|食|堡|烤|炸"),
))

# --- Income classification rules (first match wins) -------------------------
INCOME_RULES = _compile_rules((
    ("报销", r"报销|差旅报销|公费|经费|垫付归还|垫付回款"),
    ("退款返现", r"退款|退货|退单|退费|返现|返利|退税|个税退税|押金退还|退押金|赔付|理赔|补贴退|现金券|立减金"),
    ("理财收益", r"理财|利息|收益|股息|分红收益|基金|股票|余额宝|零钱通|定存|债券|派息|盈利|浮盈|分红"),
    ("二手闲置", r"闲鱼|转转|二手|闲置|回血|回收|卖书|卖卡|出掉|卖出|卖了"),
    ("奖金", r"奖金|年终奖|季度奖|绩效奖|提成|奖学金|助学金|竞赛奖|比赛奖|激励金|全勤奖"),
    ("兼职", r"兼职|外包|私活|副业|接单|稿费|咨询费|家教|打赏|自媒体|创作激励|流量主|佣金|返佣|讲课费|评审费|审稿费|翻译费|劳务"),
    ("工资", r"工资|薪资|薪水|月薪|发薪|底薪|绩效|补贴|津贴|餐补|房补|交通补|实习|助研|助教|薪酬|发钱"),
    ("红包转账", r"红包|转账|收款|压岁钱|份子|随礼|AA|平摊|代付|还钱|还款|生活费|零花钱|父母|爸妈|爸爸|妈妈|家里转|转给我"),
))

# --- Income vs expense intent heuristics for quick text ---------------------
_EXPLICIT_EXPENSE_RE = re.compile(
    r"(?:支出|消费|花了|花费|买了|买了个|购买|付了|支付给|付款给|扣款|发红包|发了红包|送礼|随礼|份子钱|转给|转账给|借给|还花呗|还信用卡|还房贷|充话费)"
)
_EXPLICIT_INCOME_RE = re.compile(
    r"(?:收入|进账|入账|到账|收到|收款|收了|赚了|赚到|挣了|领了|领到|发工资|发薪|发奖金|收红包|抢红包|还我|还给我|转给我|转账给我|打给我|回血|卖出|出闲置)"
)
_STRONG_INCOME_NOUN_RE = re.compile(
    r"(?:工资|薪资|薪水|月薪|底薪|奖金|年终奖|奖学金|助学金|提成|兼职|外包|私活|副业|稿费|劳务费?"
    r"|报销|退税|返现|返利|退押金|押金退还|退款|退货|理财收益|基金收益|余额宝收益|零钱通收益|利息|股息|分红|生活费|压岁钱|助研|助教)"
)
_EXPENSE_BUY_VERB_RE = re.compile(r"(?:买|购|花|付|发|送|交|扣|给)")


def detect_entry_type(text: str, sign: str = "") -> str:
    """Infer `'income'` vs `'expense'` from explicit sign and Chinese keywords."""
    if sign == "+":
        return "income"
    if sign == "-":
        return "expense"
    raw = str(text or "")
    if _EXPLICIT_INCOME_RE.search(raw):
        return "income"
    if _EXPLICIT_EXPENSE_RE.search(raw):
        return "expense"
    if _STRONG_INCOME_NOUN_RE.search(raw) and not _EXPENSE_BUY_VERB_RE.search(raw):
        return "income"
    return "expense"


def classify_entry(text: Any, entry_type: str = "expense") -> str:
    """Deterministic keyword classifier for both expenses and income."""
    raw = str(text or "")
    if entry_type == "income":
        for name, pattern in INCOME_RULES:
            if pattern.search(raw):
                return name
        return "其他收入"
    for name, pattern in EXPENSE_RULES:
        if pattern.search(raw):
            return name
    return "其他"


def classify_expense(text: Any) -> str:
    """Backward-compatible expense classifier."""
    return classify_entry(text, "expense")


def normalize_category(category: str, entry_type: str = "expense") -> str:
    if entry_type == "income":
        return category if category in INCOME_CATEGORIES else "其他收入"
    return category if category in EXPENSE_CATEGORIES else "其他"


# --- Payment method matching (richer aliases) -------------------------------
_PAYMENT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?:微信支付|微信零钱|零钱通|微信|(?<![A-Za-z])wx(?![A-Za-z]))", re.IGNORECASE), "微信"),
    (re.compile(r"(?:支付宝|花呗|余额宝|(?<![A-Za-z])(?:zfb|alipay)(?![A-Za-z]))", re.IGNORECASE), "支付宝"),
    (re.compile(
        r"(?:银行卡|储蓄卡|借记卡|信用卡|刷卡|云闪付|银联|Apple\s?Pay|(?<![A-Za-z])(?:visa|mastercard)(?![A-Za-z])"
        r"|招商银行|招行|工商银行|工行|建设银行|建行|农业银行|农行|中国银行|中行|交通银行|交行|邮储银行|中信银行|光大银行|平安银行|民生银行|浦发银行|兴业银行|广发银行)",
        re.IGNORECASE,
    ), "银行卡"),
    (re.compile(r"(?:现金|(?<![A-Za-z])cash(?![A-Za-z]))", re.IGNORECASE), "现金"),
)


def extract_payment_method(text: str) -> tuple[str, str]:
    """Return `(payment_method, text_with_method_removed)`."""
    method = ""
    cleaned = text
    for pattern, target in _PAYMENT_PATTERNS:
        if pattern.search(cleaned):
            method = target
            cleaned = pattern.sub(" ", cleaned)
    return method, cleaned

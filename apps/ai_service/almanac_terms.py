"""口語說法 → 農民曆宜忌用語的對照表。

農民曆的宜忌欄位用的是「入宅」「嫁娶」「立券」這種傳統用語，使用者問事時寫的
卻是「搬家」「結婚」「簽約」。這份對照表負責把兩邊接起來：先用關鍵字判斷使用者
問的是不是農民曆有記載的事項，再把它換成農民曆本身的用語，才能拿去比對每日宜忌。
"""

ALMANAC_TOPICS: list[dict] = [
    {
        "topic": "搬家入宅",
        "keywords": ["搬家", "搬遷", "喬遷", "入厝", "入宅", "搬進", "搬到", "遷居", "移徙", "搬移"],
        "terms": ["入宅", "移徙", "搬移"],
    },
    {
        "topic": "結婚嫁娶",
        "keywords": ["結婚", "嫁娶", "婚禮", "訂婚", "提親", "下聘", "文定", "納采", "訂盟", "完婚"],
        "terms": ["嫁娶", "訂盟", "納采"],
    },
    {
        "topic": "開市開業",
        "keywords": ["開業", "開店", "開幕", "開張", "創業", "開市", "新店", "做生意"],
        "terms": ["開市"],
    },
    {
        "topic": "簽約交易",
        "keywords": ["簽約", "合約", "契約", "交易", "買賣", "成交", "過戶", "立券"],
        "terms": ["立券", "交易"],
    },
    {
        "topic": "求財納財",
        "keywords": ["求財", "納財", "收款", "進帳", "入金", "投資"],
        "terms": ["納財"],
    },
    {
        "topic": "動土修造",
        "keywords": ["動土", "動工", "施工", "裝修", "裝潢", "修繕", "修造", "蓋房", "建屋", "上梁", "豎柱"],
        "terms": ["動土", "修造", "豎柱", "上梁"],
    },
    {
        "topic": "出行遠行",
        "keywords": ["出行", "出差", "旅行", "旅遊", "出遊", "出國", "遠行", "搭機", "啟程"],
        "terms": ["出行"],
    },
    {
        "topic": "求醫治病",
        "keywords": ["看病", "就醫", "求醫", "治病", "手術", "開刀", "療程", "住院"],
        "terms": ["求醫", "治病"],
    },
    {
        "topic": "安床",
        "keywords": ["安床", "換床", "新床", "擺床"],
        "terms": ["安床"],
    },
    {
        "topic": "祭祀祈福",
        "keywords": ["祭祀", "拜拜", "祈福", "還願", "謝神", "安神", "開光", "齋醮"],
        "terms": ["祭祀", "祈福", "開光", "齋醮"],
    },
    {
        "topic": "求嗣生子",
        "keywords": ["求子", "求嗣", "懷孕", "生小孩", "生子", "備孕"],
        "terms": ["求嗣"],
    },
    {
        "topic": "喪葬安葬",
        "keywords": ["安葬", "下葬", "喪事", "告別式", "進塔", "移柩", "破土", "入殮"],
        "terms": ["安葬", "破土", "入殮", "移柩"],
    },
    {
        "topic": "理髮整容",
        "keywords": ["理髮", "剪髮", "剃頭", "整手足甲"],
        "terms": ["理髮", "整手足甲"],
    },
    {
        "topic": "栽種",
        "keywords": ["栽種", "種植", "播種", "種樹"],
        "terms": ["栽種"],
    },
    {
        "topic": "納畜牧養",
        "keywords": ["養寵物", "養狗", "養貓", "納畜", "牧養", "養殖"],
        "terms": ["納畜", "牧養"],
    },
    {
        "topic": "作灶安廚",
        "keywords": ["作灶", "安灶", "換廚具", "裝廚房"],
        "terms": ["作灶"],
    },
]


def detect_almanac_topics(*texts: str) -> list[dict]:
    """從使用者文字中找出農民曆有記載的事項。

    回傳每一個命中的主題，附上命中的關鍵字與對應的農民曆宜忌用語；
    沒有命中就回傳空 list，呼叫端據此決定要不要自動擇日。
    """
    haystack = " ".join(text for text in texts if text)
    if not haystack:
        return []

    matched = []
    for item in ALMANAC_TOPICS:
        hits = [keyword for keyword in item["keywords"] if keyword in haystack]
        if hits:
            matched.append({
                "topic": item["topic"],
                "keywords": hits,
                "terms": list(item["terms"]),
            })
    return matched


def topic_terms(topics: list[dict]) -> list[str]:
    terms: list[str] = []
    for topic in topics:
        for term in topic["terms"]:
            if term not in terms:
                terms.append(term)
    return terms

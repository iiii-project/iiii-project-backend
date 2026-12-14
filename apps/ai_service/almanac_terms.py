"""口語說法 → 農民曆宜忌用語的對照表與模糊比對。

農民曆的宜忌欄位用的是「入宅」「嫁娶」「立券」這種傳統用語，使用者問事時寫的
卻是「搬家」「結婚」「簽約」。這份對照表負責把兩邊接起來：先判斷使用者問的是
不是農民曆有記載的事項，再把它換成農民曆本身的用語，才能拿去比對每日宜忌。

比對不是只認完全一致的詞。中文問事常寫成「想搬個新家」「把店重新開起來」這種
插字、拆開、換字的講法，逐字比對會整批漏掉，所以改用三層由嚴到寬的判斷：
完全出現 → 字元順序沒變、中間只插了一兩個字 → 字面高度相似（bigram）。
每層給不同分數，低於門檻就不算命中，避免把不相干的問事硬塞進擇日。
"""

from difflib import SequenceMatcher

ALMANAC_TOPICS: list[dict] = [
    {
        "topic": "搬家入宅",
        "keywords": [
            "搬家", "搬遷", "喬遷", "入厝", "入宅", "搬進", "搬到", "遷居", "移徙", "搬移",
            "搬新家", "換房子", "換地方住", "搬出去", "新居", "入新厝", "遷入",
        ],
        "terms": ["入宅", "移徙", "搬移"],
    },
    {
        "topic": "結婚嫁娶",
        "keywords": [
            "結婚", "嫁娶", "婚禮", "訂婚", "提親", "下聘", "文定", "納采", "訂盟", "完婚",
            "娶老婆", "嫁人", "婚期", "辦喜事", "登記結婚", "迎娶", "歸寧",
        ],
        "terms": ["嫁娶", "訂盟", "納采"],
    },
    {
        "topic": "開市開業",
        "keywords": [
            "開業", "開店", "開幕", "開張", "創業", "開市", "新店", "做生意",
            "開公司", "展店", "營業", "重新開張",
        ],
        "terms": ["開市"],
    },
    {
        "topic": "簽約交易",
        "keywords": [
            "簽約", "合約", "契約", "交易", "買賣", "成交", "過戶", "立券",
            "簽合約", "簽合同", "下訂", "買房", "賣房", "買車", "賣車", "談生意",
        ],
        "terms": ["立券", "交易"],
    },
    {
        "topic": "求財納財",
        "keywords": ["求財", "納財", "收款", "進帳", "入金", "投資", "理財", "存錢", "收帳"],
        "terms": ["納財"],
    },
    {
        "topic": "動土修造",
        "keywords": [
            "動土", "動工", "施工", "裝修", "裝潢", "修繕", "修造", "蓋房", "建屋", "上梁", "豎柱",
            "整修", "翻修", "破土動工", "蓋房子", "修房子",
        ],
        "terms": ["動土", "修造", "豎柱", "上梁"],
    },
    {
        "topic": "出行遠行",
        "keywords": [
            "出行", "出差", "旅行", "旅遊", "出遊", "出國", "遠行", "搭機", "啟程",
            "出門", "遠門", "出發", "長途", "國外",
        ],
        "terms": ["出行"],
    },
    {
        "topic": "求醫治病",
        "keywords": [
            "看病", "就醫", "求醫", "治病", "手術", "開刀", "療程", "住院",
            "看醫生", "動手術", "回診", "複診",
        ],
        "terms": ["求醫", "治病"],
    },
    {
        "topic": "安床",
        "keywords": ["安床", "換床", "新床", "擺床", "買床", "移床"],
        "terms": ["安床"],
    },
    {
        "topic": "祭祀祈福",
        "keywords": [
            "祭祀", "拜拜", "祈福", "還願", "謝神", "安神", "開光", "齋醮",
            "安神位", "謝平安", "點光明燈", "進香", "祭拜", "掃墓",
        ],
        "terms": ["祭祀", "祈福", "開光", "齋醮"],
    },
    {
        "topic": "求嗣生子",
        "keywords": ["求子", "求嗣", "懷孕", "生小孩", "生子", "備孕", "生寶寶", "做試管"],
        "terms": ["求嗣"],
    },
    {
        "topic": "喪葬安葬",
        "keywords": [
            "安葬", "下葬", "喪事", "告別式", "進塔", "移柩", "破土", "入殮",
            "撿骨", "做法事", "辦後事",
        ],
        "terms": ["安葬", "破土", "入殮", "移柩"],
    },
    {
        "topic": "理髮整容",
        "keywords": ["理髮", "剪髮", "剃頭", "整手足甲", "剪頭髮", "修指甲"],
        "terms": ["理髮", "整手足甲"],
    },
    {
        "topic": "栽種",
        "keywords": ["栽種", "種植", "播種", "種樹", "種花", "種菜"],
        "terms": ["栽種"],
    },
    {
        "topic": "納畜牧養",
        "keywords": ["養寵物", "養狗", "養貓", "納畜", "牧養", "養殖", "帶寵物回家"],
        "terms": ["納畜", "牧養"],
    },
    {
        "topic": "作灶安廚",
        "keywords": ["作灶", "安灶", "換廚具", "裝廚房", "換爐子", "做廚房"],
        "terms": ["作灶"],
    },
]

EXACT_SCORE = 1.0
GAPPED_SCORE = 0.85
SIMILAR_SCORE = 0.72
MATCH_THRESHOLD = 0.7
# 插字容忍度：「搬家」要能對到「搬個新家」，但不能把隔了一整句的兩個字湊成一組。
MAX_GAP = 3


def _bigrams(text: str) -> set[str]:
    return {text[i: i + 2] for i in range(len(text) - 1)}


def _dice(a: str, b: str) -> float:
    ga, gb = _bigrams(a), _bigrams(b)
    if not ga or not gb:
        return SequenceMatcher(None, a, b).ratio()
    return 2 * len(ga & gb) / (len(ga) + len(gb))


def _gapped_span(keyword: str, text: str) -> bool:
    """關鍵字的字元依序出現，中間插入的字數在容忍範圍內。

    「搬家」對得上「搬個新家」，對不上「搬走以後那個家」。
    """
    start = 0
    while True:
        first = text.find(keyword[0], start)
        if first == -1:
            return False
        pos = first
        ok = True
        for char in keyword[1:]:
            found = text.find(char, pos + 1)
            if found == -1 or found - pos - 1 > MAX_GAP:
                ok = False
                break
            pos = found
        if ok:
            return True
        start = first + 1


def _similar_window(keyword: str, text: str) -> bool:
    """字面高度相似：少一字或多一字的講法（「告別式」↔「告別儀式」）也算命中。

    只對三字以上的關鍵字開放；兩字詞只有一組 bigram，放寬會大量誤判。
    """
    size = len(keyword)
    if size < 3:
        return False
    # 視窗不能比關鍵字短太多：拿「房子」去比「換房子」會因為共用一組 bigram 而誤判。
    for width in range(max(3, size - 1), size + 2):
        for i in range(len(text) - width + 1):
            if _dice(keyword, text[i: i + width]) >= 0.6:
                return True
    return False


def _keyword_score(keyword: str, text: str) -> float:
    if len(keyword) < 2:
        return 0.0
    if keyword in text:
        return EXACT_SCORE
    if _gapped_span(keyword, text):
        return GAPPED_SCORE
    if _similar_window(keyword, text):
        return SIMILAR_SCORE
    return 0.0


def detect_almanac_topics(*texts: str) -> list[dict]:
    """從使用者文字中找出農民曆有記載的事項。

    回傳每一個命中的主題，附上命中的關鍵字、比對分數與對應的農民曆宜忌用語；
    沒有命中就回傳空 list，呼叫端據此決定要不要自動擇日。
    """
    haystack = " ".join(text for text in texts if text)
    if not haystack:
        return []

    matched = []
    for item in ALMANAC_TOPICS:
        hits = []
        best = 0.0
        for keyword in item["keywords"]:
            score = _keyword_score(keyword, haystack)
            if score >= MATCH_THRESHOLD:
                hits.append(keyword)
                best = max(best, score)
        if hits:
            matched.append({
                "topic": item["topic"],
                "keywords": hits,
                "score": round(best, 2),
                "terms": list(item["terms"]),
            })
    matched.sort(key=lambda item: item["score"], reverse=True)
    return matched


def topic_terms(topics: list[dict]) -> list[str]:
    terms: list[str] = []
    for topic in topics:
        for term in topic["terms"]:
            if term not in terms:
                terms.append(term)
    return terms

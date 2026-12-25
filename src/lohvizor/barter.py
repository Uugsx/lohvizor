"""Что продавец написал про обмен: согласен ли, на что, кто доплачивает и сколько.

Слова об обмене стоят и там, где меняться не хотят: «без обмена», «меняли экран», «обмен и возврат 14 дней»,
«trade-in: выкупим ваш старый телефон». Поэтому сначала отбрасываем чужое, потом смотрим отказ, и только потом условия.
"""
from __future__ import annotations

import bisect
import html
import itertools
import re
from dataclasses import dataclass
from functools import lru_cache

from . import editions, goods, match
from .normalize import CAR_WORDS, CARS, is_car, norm_text, one_script, word_rx

YES, NO, SHOP, SILENT = "yes", "no", "shop", ""
YOU, THEM, BOTH, EVEN = "you", "them", "both", "even"  # кто доплачивает: ты, продавец, как договоритесь, никто
EXACT, FITS, ANY, CLOSE, OTHER = "exact", "fits", "any", "close", "other"
LEVELS = (EXACT, FITS, ANY, CLOSE, OTHER)  # от «хочет именно это» до «хочет другое»
MAX_WANTS = 140
WINDOW = 400     # фраза длиннее этого уже не про обмен: набор ключевых слов без точек
MAX_ROOTS = 40   # столько раз ищем слово «обмен» в одном объявлении

_TAG = re.compile(r"<[^>]+>")
_ROOT = re.compile(
    r"(?<!\w)(?:обмен(?!н)\w*|обмін(?!н)\w*|поменяю\w*|поменяюсь|поміняю\w*|махнусь|бартер\w*|меняю(?:сь)?\b|міняю\b"
    r"|obmen\w*|almash(?:aman|amiz|ish|ishga|may\w+|t[iı]r(?!i?[lb]|gan|di)\w*|in(?!gan|di)\w*)\b|ayirbosh\w*|айирбош\w*|алмаш(?:аман|амиз|иш|ишга|ам|уу|май\w+|т[иы]р(?!и?[лб]|ган|ди)\w*|ин(?!ган|ди)\w*)\b"
    r"|алишаман|alishaman|айырбас\w*|ауыстырам\w*|алмастырам\w*|(?<!под )ключ\s+(?:в|на)\s+ключ|schimb(?:uri|urile|ul)?\b|zamian\w*|zamieni\w*|замян\w*|troco\b|troca\b|trocas\b|permut\w+"
    r"|tausch\w*|[ée]chang\w*|cambio\s+por|scambi\w*|takas\w*|trade[sd]?\b(?![\s-]*in\b)|trading\b|swap\w*|keičiu|mainau|maiņa|vahetan|vyměním|vymením|zamjena\w*|mijenjam)", re.I)
_OWN_VERB = re.compile(r"(?:меняю|обменя|поменя|міняю|обміня|поміня|махн|almash|алмаш|zamieni|troco|keičiu|mainau|vahetan|vym|mijenjam)", re.I)
# обмен тут не сделка: возврат по гарантии, передача данных, обменный фонд
_ASIDE = re.compile(r"обмен\w*\s*(?:и|или|/)\s*возврат|обмен\w*\s+(?:данн|опыт|валют|сообщ|информац|брак|ключ(?!\s+(?:в|на)\s+ключ))\w*|обмен\w*\s+по\s+гарант", re.I)
_ASIDE_BEFORE = re.compile(r"(?:(?:возврат|проверк)\w*\s*(?:и|или|/|,)|дн\w{1,3}\s+(?:на|для)|\bпо|гарант\w+\s+(?:на|и)|пункт\w*|ребл\w*)\s*$", re.I)
_PART = re.compile(r"^\s*(?:в\s+связи|из-за|так\s+как|потому|т\.\s?к)|^\W*(?:\w+\W+){0,3}?(?:экран|диспле|стекл|модул|батаре|аккум|акб|корпус|крышк|камер|термо|паст|кулер|резин|масл|batar|bater|akku|display|screen|ecran|ekran)", re.I)
_NO_BEFORE = re.compile(r"(?:\bбез|\bне|\bнет|\bни|\bникак\w+|\bкроме|\bfara|\bfără|\bnu\b(?:\s+\w+){0,3}|\bnie\b|\bbez\b|\bno\b|\bnot\b|\bnon\b|\bsem\b|\bnão\b|\bsin\b|\bpas\s+d(?:['’]|e\b)?|\baucun\b|\bsans|\bkein\w*|\bне\s+предлагать)"
                        r"(?:[\s,/-]+(?:торг\w*|и|а|or|и/или|на|рассматрива\w+|интерес\w+|предлага\w+|нужен|нужн\w+|хочу|буду|de|for)){0,4}[\s/,-]*$", re.I)
_ONLY_SALE = re.compile(r"только\s+(?:продажа|продаю|за\s+деньги|деньги|нал\w*)|faqat\s+(?:sot\w+|pul\w*|naqd\w*)|фа[кқ]ат\s+(?:сот\w+|пул\w*|на[кқ]д\w*)", re.I)
# «обмен только на деньги»: это продажа
_FOR_MONEY = re.compile(r"^\W{0,3}(?:(?:только|исключительно|faqat|фа[кқ]ат|bor|бор|на|за|for|only)\s+){0,3}(?:деньги|денежк\w*|наличк\w*|наличны\w*|pulga|пулга|naqd\w*|на[кқ]д\w*|cash)(?!\w)", re.I)
# узбекский, казахский и киргизский отказ: «qiziqmas», «kerak emas», «qilmayman», «керек емес». Слово со смыслом «да» его отменяет
_NO_TURKIC = re.compile(r"^\W{0,3}(?:(?!(?:bor|бор|бар|есть|faqat|фа[кқ]ат|только|на|na|bo.?ladi|бўлади|болады|болот)(?!\w)|\w+[gг][aа](?!\w))[\w'’‘ʻ`]+[\s,/]+){0,3}?"
                        r"(?:e?mas(?!\w)|эмас|емес|kera[kg]\s*mas|кера[кг]\s*мас|(?:qizi[qk]|[кқ]изи[кқ])\w*m[ao]\w*|(?:qizi[qk]|[кқ]изи[кқ])\w*м[ао]\w*"
                        r"|[\w'’‘ʻ`]+ma(?:yman|ymiz|ydi|ysiz|ng|ngiz|ngla\w*|sin)(?!\w)|[\w'’‘ʻ`]+ма(?:йман|ймиз|йди|йсиз|нг|нгиз|син)(?!\w)"
                        r"|\w+[мпб][ае]й(?:м[ыі]н|м|д[ыі]|т)(?!\w)|жо[кқ](?!\w))", re.I)
_NO_ROOT = re.compile(r"^(?:almash|алмаш)\w*?(?:may|май)|s[iı]z$|с[иы]з$", re.I)
_ANSWER_NO = re.compile(r"^\W*(?:нет\w?|не\s|неа|net\w?|no|nope|yo\W?q|yuq|yuk|yok|й[ўуо]?[кқ]\w?|жо[кқ])(?!\w)", re.I)
_NO_AFTER = re.compile(r"^(?:\s*(?:,|/|\bи\b|\bили\b|\bh[aá]m\b|\bva\b)\s*\w+){1,3}\s+(?:нет|[yj]o.{0,2}q)\b|^\W{0,3}(?:(?:и|или|/)?\s*(?:торг\w*|вариант\w*|variant\w*|техник\w*|бартер\w*|обмен\w*|т\.?\s?д|т\.?\s?п|меня|мне|пожалуйста|вообще|совсем|тоже|никак\w+)\W{1,3}){0,3}"
                       r"(?:нету?\b|netu?\b|n[ey]\s+(?:interes|predlag|pred|nu[jz]|nad|rassm|xochu|hochu|bud)\w*|(?:no|non|não|nao)\s*(?:$|[,;)])|not\s+(?:accept|interest|possib|want|consider)\w*|nicht\b|ausgeschl\w*|impossib\w*|refus\w*|не(?!\s+(?:только|важно|обязател|против|исключ))\b|ни\s+на|неинтерес|недоступ|исключ|yo\b|y[oóòu].{0,2}[qk]\b|йў?қ\b|й?ю[кх]\w*|йук\w*|йух\w*|йок\b|kerakm\w+|керакм\w+|жок\b|жоқ\b|nie\b|exclus|qilinmaydi|қилинмайди|бўлмайди|bo.?lmaydi)", re.I)
# «другие варианты не предлагать, обмен на 16»: отказ не от обмена, а от всего остального
_OTHERS_NO = re.compile(r"(?:друг\w+|ин\w{2}|остальн\w+|прочи\w+)\s+(?:(?:вариант|предложени|обмен)\w*\s+)?(?:даже\s+)?(?:не|нет)(?:\s+\w+){0,2}\W*$", re.I)
_DENIAL = re.compile(r"\bне\b|\bнет\b|yo.?q|emas|не(?:интерес|рассм)", re.I)
_LEFT_OUT = re.compile(r"(?:друг\w+|ин\w{2}|остальн\w+|прочи\w+)\s+(?:вариант\w*|предложени\w*)?\s*(?:для\s+|на\s+)?$", re.I)
_TRADE_IN = re.compile(r"(?:trade|трейд|трэйд)\W{0,5}(?:in\b|ин\b)|в\s+зач[её]т|выкуп\w*|скупк\w*|скупа\w+|обмен\w*\s+(?:(?:вашего|вашу|ваше|вашей|любой)\s+)?стар\w+"
                       r"|сда(?:ть|йте|вайте)\s+(?:свой|свою|сво[её]|стар\w+)|buyback", re.I)
_STORE = re.compile(r"(?<!без )(?:рассрочк|кредит)(?!\w*\s+нет)|магазин|работаем|ежедневно|режим\s+работ|наш\w*\s+(?:сайт|адрес|сервис)|скупк|выкуп|покупаем|приходите|у\s+нас\s+(?:можно|вы)", re.I)
# «обменяйте старое на новое», «вы можете обменять», «обмен вашего товара на наш»: так говорит магазин
_CLERK = re.compile(r"^(?:обменя(?:йт\w*|ем)|обменива(?:ем|йте))|(?:вы\s+)?можете\s+(?:\w+\s+)?обменять|можно\s+(?:\w+\s+)?обменять|обмен\w*\s+(?:ваш\w+|стар\w+|люб\w+\s+стар\w+)\s+\w+", re.I)
_YOURS = re.compile(r"^(?:люб\w+\s+)?(?:ваш\w*|сво\w+)\s+(?:устройств|техник|вариант|товар|девайс|гаджет|вещ)\w*\W*$", re.I)
_ANY = re.compile(r"люб\w+\s+(?:вариант|техник|ваш|друг|предлож|вещ|товар|устройств)|предлагайте|предложите|ваши\s+(?:вариант|предложен)|интересн\w+\s+(?:вариант|предложен)|рассмотрю\s+(?:все|разн|вариант|предложен|и\s+друг)"
                  r"|(?:что|чем)[\s-]*(?:нибудь|либо|то)|разн\w+\s+вариант|есть\s+вариант|и\s+т\.?\s?д|anything|any\s+offer|propuner|oferte|variantlar|вариантлар", re.I)
_STRICT = re.compile(r"(?:faqat|фа[кқ]ат)\s+(?!pul|пул|naqd|на[кқ]д)[^.!\n]{1,40}?(?:ga|га|ka|ка|qa|қа)(?!\w)|(?:обмен|меняю)\w*\s+только|только\s+(?:обмен\w*\s+)?на\b|друг\w+\s+(?:вариант\w*|предложен\w*)[^.!\n]{0,25}\bне\b", re.I)
# после чего начинается то, что хотят взамен
_TO = re.compile(r"^(?P<own>[^:,;]{0,70}?)(?:(?<!\w)(?:только\s+)?(?:на|for|cu|pe|na|(?:за|za)(?!\s*\d)|gegen|contre|por|con|pret|į)\s+(?!ваш\w*\s+услов|выгодн|сам\w+\s+выгодн|встреч|мест|улиц|фото|гран\w+|экран\w*|корпус\w*|процессор\w*|гарант\w*)|\s*:\s*)(?P<to>.+)$", re.I | re.S)
# начало фразы без смысла: «Obmen ham bor, …», «Обмен есть, только …»
_LEAD = re.compile(r"^[\s,:–-]*(?:(?:ham|[хҳ]ам|bor|бор|бар|есть|возможен|bo.?ladi|б[уў]лади|qilaman|qilamiz|qilaymiz|[кқ]илам\w*|mumkin|мумкин|faqat|фа[кқ]ат|интересует|интересен)(?!\w)[\s,:–-]*)+", re.I)
# «iPhone 15 ga», «kurtkaga», «noutbukka»: узбекское «на что»
_DATIVE = re.compile(r"^(?P<to>[^.!\n]{1,70}?)\s*(?:lari|model\w*?)?(?:(?<!\byo)(?<!\bve)(?<!\bme)(?<!\bse)ga|га|(?<=k)ka|(?<=q)qa|(?<=к)ка|(?<=қ)қа)(?!\w)", re.I)
_TAKE = re.compile(r"^\W*(?P<to>[^.!\n]{2,60}?)\s+(?:ham\s+|[хҳ]ам\s+)?(?:ol[ai]man|olamiz|ол[аи]ман|оламиз)(?!\w)", re.I)
_GA = re.compile(r"(?:\s+(?:lar?|лар?)(?:\s?(?:ga|га))?|(?<=[\w+])\s+(?:ga|га|ka|ка|qa|қа)|(?<=[a-z\d]{3})(?<!\byo)(?<!\bve)(?<!\bme)(?<!\bse)ga)(?=\s*(?:$|[,/;]|yoki|ёки|ham|[хҳ]ам|va\s|ва\s|или))", re.I)
_UZ_ROOT = re.compile(r"obmen|almash|ayirb|айирб|алмаш|алиш|alish", re.I)
_UZ_END = re.compile(r"[\s,]+(?:(?:ham|[хҳ]ам|bor|бор|bo.?lsa|б[уў]лса|kerak|керак|ol[ai]man|ол[аи]ман|almash\w*|алмаш\w*|obmen\w*|qilaman|[кқ]иламан|qiziq\w*|[кқ]изи[кқ]\w*)[\s,]*)+$", re.I)
_NUM = r"[\d][\d\s.,]*(?:mln|млн|миллион\w*|ming|минг|тыс\w*|k(?!\w)|к(?!\w))?\s*(?:\$|so.?m|с[уў]м|usd|у\.?\s?е\.?)?"
# слова о доплате внутри фразы: они не часть желания
_PAY_UZ = re.compile(rf"(?:{_NUM}\s*)?(?:ustiga|устига|ustidan|устидан)(?:\s+(?:ham|[хҳ]ам|pul|пул|ozgina|biroz|{_NUM}))*\s*(?:(?:ber|бер|ol[aiy]|ол[аи]|qo.?sh|[кқ][уў]ш|doplat|доплат)\w*)?"
                     rf"|(?:{_NUM}\s*)?(?<!\w)(?:pul|пул)\s+(?:qo.?sh|[кқ][уў]ш|ber|бер)\w*|(?<!\w)(?:farq|фар[кқ]|raznits|разниц|d[ao]p+l?at)\w*(?:\s+(?:{_NUM}\s*)?(?:ber|бер|ol|ол|qil|[кқ]ил)\w*)?", re.I)
_EVEN_WORDS = r"ключ\s+(?:в|на)\s+ключ|баш\s+на\s+баш|(?<![\w.,])1\s*(?:в|к|на|ga|га|:)\s*1(?![\w.,])|один\s+(?:к|в)\s+од(?:ному|ин)\b|te(?:n|ng|ngm|ppa)a?[\s-]?teng\b|т(?:енг?м?а|еппа)[\s-]?тенг"
_EVEN_CUT = re.compile(rf"[\s,]*(?:{_EVEN_WORDS})", re.I)
# «на что угодно», «istalgan narsaga»: желания нет, годится любое
_ALL = re.compile(r"^\W*(?:на\s+)?(?:что\s+угодно|вс[её](?:\s+(?:подряд|что\s+угодно))?|разное|люб(?:ое|ой|ую|ые)(?:\s+(?:вещ\w*|вариант\w*|товар\w*))?|равноценн\w*(?:\s+(?:вещ\w*|вариант\w*|товар\w*|обмен\w*))?"
                  r"|(?:istalgan|исталган|har\s+qanday|[хҳ]ар\s+[кқ]андай|hamma|[хҳ]амма)\w*(?:\s+(?:nars|нарс|variant|вариант|tovar|товар)\w*)?|anything|whatever)\W*$", re.I)
# «Obmen bor 12/13 mini», «обмен 13 pro»: в объявлении об iPhone хватает номера
_BARE = re.compile(r"^\s*(?:(?:bor|бор|есть|на)\s*:?\s*)?(?P<to>\d{1,2}(?![\d.]|\s*(?:%|\$|gb|гб|tb|тб|oy|ой\b|мес|дн|ming|тыс|шт|x|х))(?:\s*(?:pro|max|mini|plus|про|макс|мини|плюс)|\s*(?:/|,|\byoki\b|\bva\b|\bили\b|\bи\b)|\s?(?:dan|дан|-)|\s*(?:ga|га)?\s*$)[^.!\n]{0,60})", re.I)
_TO_UZ = re.compile(r"([\w+][\w +./-]{1,40}?)\s*(?:ga|га|(?<=k)ka|(?<=q)qa|(?<=к)ка|(?<=қ)қа)\s*$", re.I)
_CUT = re.compile(rf"[\s,]*(?:{_EVEN_WORDS})", re.I)
# «на что угодно», «istalgan narsaga»: желания нет, годится любое
_ALL = re.compile(r"^\W*(?:на\s+)?(?:что\s+угодно|вс[её](?:\s+(?:подряд|что\s+угодно))?|разное|люб(?:ое|ой|ую|ые)(?:\s+(?:вещ\w*|вариант\w*|товар\w*))?|равноценн\w*(?:\s+(?:вещ\w*|вариант\w*|товар\w*|обмен\w*))?"
                  r"|(?:istalgan|исталган|har\s+qanday|[хҳ]ар\s+[кқ]андай|hamma|[хҳ]амма)\w*(?:\s+(?:nars|нарс|variant|вариант|tovar|товар)\w*)?|anything|whatever)\W*$", re.I)
# «Obmen bor 12/13 mini», «обмен 13 pro»: в объявлении об iPhone хватает номера
_BARE = re.compile(r"^\s*(?:(?:bor|бор|есть|на)\s*:?\s*)?(?P<to>\d{1,2}(?![\d.]|\s*(?:%|\$|gb|гб|tb|тб|oy|ой\b|мес|дн|ming|тыс|шт|x|х))(?:\s*(?:pro|max|mini|plus|про|макс|мини|плюс)|\s*(?:/|,|\byoki\b|\bva\b|\bили\b|\bи\b)|\s?(?:dan|дан|-)|\s*(?:ga|га)?\s*$)[^.!\n]{0,60})", re.I)
_TO_UZ = re.compile(r"([\w+][\w +./-]{1,40}?)\s*(?:ga|га|qa|ка)\s*$", re.I)
_CUT = re.compile(r"\s*[,(]?\s*\+\s*\d[\d\s.,]*(?:\$|€|₽|₸|у\.?\s?е|млн|mln|тыс|ming|к\b|k\b).*$|\s*[,(]?\s*(?:(?:\b(?:с|со|или|можно|возможн\w*|плюс)\b|\+)\s*)*\b(?:(?:ваш|мо|тво|небольш|любо)\w*\s+(?:или\s+(?:с\s+)?(?:мо|ваш)\w*\s*)?)?(?:доп(?:лат\w*|лачу|лачива\w*)?\b|торг\w*|прода[мюж]\w*|звон\w*|пиш\w*|писать|обращ\w*|предлагайте|состояни\w*|"
                  r"в\s+(?:хорош|отличн|идеальн|полн)\w*|телефон\s+в\b|прош[уе]\b|пожалуйста|самовывоз|доставк\w*|цена\b|narx\w*|нарх\w*|(?:tel|тел)\b(?=\W*[\d+:])|diferen\w*|доп\b|сверху\b|дополнительн\w*|dopolnit\w*|разниц\w*|без\s+доплат).*$", re.I | re.S)
_STOP = re.compile(r"[.!?;\n](?!\d)")
_SPLIT = re.compile(r"\s*(?:,|/|;|\||\n|\.(?!\d)|\bили\b|\bлибо\b|\bva\b|\s+(?=(?:iphone|айфон|samsung|самсунг|xiaomi|redmi|honor|huawei|pixel|oppo|vivo|poco)\s+\w)|(?<=pro|max)\s+(?=(?!64)\d{1,2}\b)|\bи\s+(?=[a-zа-я]*\s*\w*\d)|\bили\s+же\b|\byoki\b|\bёки\b|\bsau\b|\bor\b|\blub\b|\bабо\b)\s*", re.I)

_BOTH = re.compile(r"\b(?:мо\w{1,2}|сво\w{1,2})\s*(?:[,/]|или)\s*(?:\w+\s+){0,3}ваш\w*\s+доп|\bваш\w*\s*(?:[,/]|или)\s*(?:\w+\s+){0,3}мо\w{1,2}(?:\s+доп|\b)|в\s+(?:обе|любую|ту\s+или\s+(?:иную|другую)|люб\w+)\s+сторон|с\s+любой\s+сторон|с\s+обеих\s+сторон|обоюдн|ikki\s+tomon|икки\s+томон|diferen[tț]\w*\s+(?:in|în)\s+ambele", re.I)
_EVEN = re.compile(rf"{_EVEN_WORDS}|равноценн|\bровный\s+обмен|обмен\s+ровн|straight\s+(?:swap|trade)", re.I)
_NO_PAY = re.compile(r"без\s+(?:каких[\s-]*либо\s+|всяких\s+)?доплат\w*(?:\s+(?:с|в)\s+(?:обеих|обе|любой|любую)\s+сторон\w*)?", re.I)
_GAP = r"(?:[^.!\n]|\.(?=\d)){0,25}"
_YOU_PAY = re.compile(r"(?:ваш\w*|твое[йю]|вы)\s+(?:\w+\s+){0,2}?доп(?:л\w*|\b)|доплат\w*\s+(?:с\s+)?(?:ваш\w*|вас|вашей|тебя)|\bс\s+(?:вас|тебя)\b|\bс\s+ваш\w*\s+сторон|\bдоплат(?:ите|и)\b|в\s+мою\s+сторон|\bмне\s+доплат|доплат\w*\s+мне\b"
                      rf"|(?:ustiga|устига|ustidan|устидан){_GAP}(?:ol[ai]m|berasiz|bersangiz|ол[аи]м|берасиз|берсангиз)|(?:farq|фар[кқ]|raznits|разниц|d[ao]p+l?at)\w*\s+(?:ol[ai]m|ол[аи]м|berasiz|берасиз)|plus\s+cash\s+from\s+you", re.I)
_THEY_PAY = re.compile(r"(?:\bмо(?:ей|я|ю|ими?|ой)|\bс\s+меня|\bя)\s+(?:\w+\s+){0,2}?доп(?:л\w*|\b)|\bдоплач(?:у|иваю)\b|доплат\w*\s+(?:с\s+)?(?:мо(?!ю\s+сторон)\w+|меня)|\bс\s+моей\s+сторон|в\s+вашу\s+сторон|\bвам\s+доплат"
                       rf"|\bсверху\s+(?:дам|добавлю|накину)|(?:дам|добавлю|накину)\s+{_GAP}сверху|(?:ustiga|устига|ustidan|устидан){_GAP}(?:beram|берам|qo.?sham|[кқ][уў]шам)|(?<!\w)(?:pul|пул)\s+(?:ham\s+)?(?:qo.?sham|[кқ][уў]шам|beram|берам)"
                       r"|(?:farq|фар[кқ]|raznits|разниц|d[ao]p+l?at)\w*\s+(?:beram|берам|qilam|[кқ]илам|дам)|i\s+(?:can\s+|will\s+)?add\s+cash|ofer\s+diferen", re.I)
_HIDDEN_FEE = re.compile(r"(?:скрыт\w+|дополнительн\w+|никаких|реальн\w+[^.!\n]{0,20})\s+(?:условий\s+и\s+)?доплат\w*|доплат\w*\s+за\s+(?:доставк|гарант)|без\s+доплат\s+за", re.I)
_PAID = re.compile(r"доп(?:л\w*|\b)|ustiga|устига|ustidan|устидан|diferen|d[ao]p+l?at\w*|farqi\w*|фар[кқ]и\w*|raznits\w*", re.I)
_EXTRA = re.compile(r"\bсверху\b|\bдополнительно\b|\bdopolnit\w*|\+(?=\s?\d)(?!\s?(?:998|7[\s(-]?\d|996|992|380))", re.I)  # сами по себе ни о чём: нужна сумма рядом
_SUM = re.compile(r"(?<![\w.])(\d{1,3}(?:[ \u00a0.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(млн|миллион\w*|mln|тыс\w*|тр\b|т\.\s?р|ming|минг|к\b|k\b)?\s*(\$|у\.?\s?е|usd|долл\w*|€|eur|евро|₽|руб\w*|р\b|сум\w*|so.?m\w*|₸|тенге|тг\b|lei|zł)?", re.I)
_TIMES = (("мл", 1e6), ("ми", 1e6), ("ml", 1e6), ("т", 1e3), ("к", 1e3), ("k", 1e3))
_CUR = (("$", "USD"), ("у", "USD"), ("usd", "USD"), ("долл", "USD"), ("€", "EUR"), ("eur", "EUR"), ("евро", "EUR"), ("₽", "RUB"), ("р", "RUB"),
        ("сум", "UZS"), ("so", "UZS"), ("₸", "KZT"), ("т", "KZT"), ("lei", "RON"), ("zł", "PLN"))


@dataclass(frozen=True)
class Offer:
    """Условия обмена из одного объявления."""

    stance: str = SILENT   # yes, no, shop или пусто: про обмен не написал
    wants: str = ""        # на что меняет, словами продавца
    anything: bool = False  # готов рассматривать разное
    strict: bool = False   # «только на …»
    pay: str = ""          # кто доплачивает
    amount: float = 0.0    # сколько, если назвал
    currency: str = ""     # валюта доплаты, если назвал
    quote: str = ""        # фраза, по которой это поняли


class _Text:
    """Текст объявления с границами фраз: считаем их один раз, а не на каждое слово «обмен»."""

    def __init__(self, text: str) -> None:
        self.text = text
        found = list(_STOP.finditer(text))
        self._starts, self._ends = [m.start() for m in found], [m.end() for m in found]

    def phrase(self, at: int) -> tuple[int, int]:
        """Границы фразы вокруг места `at`."""
        n = bisect.bisect_right(self._ends, at)
        start = self._ends[n - 1] if n else 0
        n = bisect.bisect_left(self._starts, at)
        stop = self._starts[n] if n < len(self._starts) else len(self.text)
        return max(start, at - WINDOW), min(stop, at + WINDOW)


def _tidy(wants: str) -> str:
    """Желание без хвостов: «iPhone 15 ga ustiga beraman» это iPhone 15."""
    out = _CUT.sub("", _EVEN_CUT.sub("", _PAY_UZ.sub(" , ", wants)))
    out = _UZ_END.sub("", out.strip(" ,"))
    return re.sub(r"\s+(?=,)|(?:,\s*)+(?=,)", "", " ".join(_GA.sub("", out).split())).strip(" ,.:+-–(\"«")[:MAX_WANTS]


def _known(text: str) -> bool:
    return bool(match.generation(text) or named(BRANDS, text) or set(norm_text(text).split()) & CAR_WORDS)


def _wants(doc: _Text, m: re.Match[str]) -> str:
    """На что меняют: слова после «на», а у узбекских фраз слово с «ga»."""
    text = doc.text
    start, end = doc.phrase(m.end())
    verb, turkic = bool(_OWN_VERB.match(m[0])), bool(_UZ_ROOT.match(m[0]))
    tail = _EVEN_CUT.sub("", _PAY_UZ.sub(" , ", text[m.end():end]))
    lead = _LEAD.match(tail)
    rest = (tail[lead.end():] if lead else tail).lstrip(" ,")
    if bare := _BARE.match(rest):
        return _tidy(bare["to"])
    before = _TO_UZ.search(text[start:m.start()].rstrip())
    if before and (turkic or re.match("обмен", m[0], re.I)):
        return _tidy(before[1]) or _tidy(before[1].split()[-1])
    if not re.match(r"\W*(?:на|na|for|cu|pe)\s", rest, re.I):
        if turkic and (take := _TAKE.match(rest)):  # «Obmenga xbox ham oliman»
            return _tidy(take["to"])
        if (after := _DATIVE.match(rest)) and (lead or turkic or named(KINDS, after["to"]) or _known(after["to"])) and (lead or len(after["to"].split()) < 6):
            return _tidy(after["to"])  # «Obmen bor: Samsung S, iPhone ga», «Obmen Gentraga»
    found = _TO.match(tail)
    if found:
        out, colon = found["to"], tail[:found.start("to")].rstrip().endswith(":")
    elif not verb and re.match(r"\s*\(?\s*\w", rest) and _known(_CUT.sub("", rest)):
        out, colon = rest, False  # «обмен samsung z flip», «Обмен iPhone 14»
    else:
        return ""
    # «Обмены на: айфон 13. Хуавей пура 70. Пиксель 8»: список продолжается следующими короткими фразами
    for _ in range(5):
        stop = doc.phrase(end + 1)[1] if end < len(text) else end
        piece = text[end + 1:stop].strip()
        if not piece or len(piece) > 28 or not match.generation(piece) or not (colon or match.generation(out)):
            break
        out, end = f"{out}, {piece}", stop
    return _tidy(out)


def _sum(text: str, start: int, end: int, plain: bool = True) -> tuple[float, str]:
    """Первая сумма в куске текста. plain: годится и голое «5000», иначе нужна валюта или «тыс»."""
    for m in _SUM.finditer(text, start, max(start, end)):
        value = float(re.sub(r"[ \u00a0.,](?=\d{3}(?!\d))", "", m[1]).replace(",", "."))
        unit, cur = (m[2] or "").lower(), (m[3] or "").lower()
        value *= next((k for begin, k in _TIMES if unit.startswith(begin)), 1)
        currency = next((c for begin, c in _CUR if cur.startswith(begin)), "")
        if currency or (value >= 1000 and (plain or unit)):  # «доплата 2 варианта» это не сумма
            return value, currency
    return 0.0, ""


def _surcharge(text: str) -> tuple[str, float, str]:
    """Кто доплачивает, сколько и в чём. «Без скрытых доплат» это про магазин, а не про обмен."""
    text = _HIDDEN_FEE.sub(" ", text)
    free = _NO_PAY.search(text)
    text = _NO_PAY.sub(" ", text)  # «без доплат с обеих сторон»: это не доплата в обе стороны
    you, they = _YOU_PAY.search(text), _THEY_PAY.search(text)
    side = BOTH if _BOTH.search(text) else YOU if you else THEM if they else EVEN if free or _EVEN.search(text) else ""
    word = _PAID.search(text)
    if side == EVEN or (side == BOTH and _BOTH.search(text)):
        return side, 0.0, ""
    value, currency = 0.0, ""
    for sure, m in [(True, word), *((False, x) for x in _EXTRA.finditer(text)), (True, you or they)]:
        if not m:
            continue
        value, currency = _sum(text, m.end(), min(len(text), m.end() + 30), sure)
        near = max(0, m.start() - 25)  # «2 mln ustiga», «500 у.е. сверху»: сумма вплотную перед словом
        if not value and (ahead := [x for x in _SUM.finditer(text, near, m.start()) if m.start() - x.end() < 3]):
            value, currency = _sum(text, ahead[-1].start(), m.start(), False)
        if value:
            break
    if not side and not word and not value:
        return "", 0.0, ""
    return side or BOTH, value, currency


@lru_cache(maxsize=20000)
def read(title: str, description: str, business: bool = False, marked: bool = False) -> Offer:
    """Разобрать объявление. marked: площадка сама пометила цену словом «Обмен»."""
    text = one_script(_TAG.sub("\n", html.unescape(f"{title}\n{description or ''}")))
    text = re.sub(r"[ \t\u00a0]+", " ", re.sub(r"(?<!\w)у\.\s?е\.?(?!\w)", "$", text))  # точки в «у.е.» не конец фразы
    doc = _Text(text)
    trade_in = _TRADE_IN.search(text)
    refused, clerk, quote, wants, spans = False, False, "", "", []  # type: ignore[var-annotated]
    anything = strict = False
    for m in itertools.islice(_ROOT.finditer(text), MAX_ROOTS):
        start, end = doc.phrase(m.end())
        before, after = text[start:m.start()], text[m.end():end]
        if _ASIDE.match(text[m.start():end]) or _ASIDE_BEFORE.search(before) or (_OWN_VERB.match(m[0]) and (_PART.match(after) or (_UZ_ROOT.match(m[0]) and _PART.search(before[-25:])))):
            continue
        if _LEFT_OUT.search(before) and _DENIAL.search(after):  # «другие варианты обмена не рассматриваю»: уточнение, а не отказ
            strict = True
            continue
        others = _OTHERS_NO.search(before[-90:])
        strict = strict or bool(others)
        denied = not others and bool(_NO_BEFORE.search(before[-120:]))
        if text[end:end + 1] == "?" and _ANSWER_NO.match(text[end + 1:end + 30]):  # «Обмен? Нет»
            denied = True
        if denied or _NO_ROOT.search(m[0]) or _NO_AFTER.match(after) or _NO_TURKIC.match(after) or _FOR_MONEY.match(after):
            refused = True
            continue
        if _CLERK.search(text[max(start, m.start() - 25):min(end, m.end() + 40)]) and not re.search(r"(?:готов|хочу|хотел\w*|могу)\s+$", before, re.I):
            clerk = True
            continue
        if (start, end) not in spans[-1:]:
            spans.append((start, end))
        asked = _wants(doc, m)
        if re.fullmatch(r"\W*(?:[yj]o.{0,2}q|йўқ|йук|нет)\W*", asked, re.I):  # «Obmen bormi: yoq»
            spans.pop()
            refused = True
            continue
        quote, wants = quote or text[start:end].strip(), wants or asked
    if not spans and trade_in and not business and not _STORE.search(text) and (to := _TO.match(text[trade_in.end():doc.phrase(trade_in.end())[1]])):
        spans, wants = [doc.phrase(trade_in.start())], _tidy(to["to"])  # частник: «trade-in на технику Apple»
        quote = text[slice(*spans[0])].strip()
    if not spans:
        if refused or _ONLY_SALE.search(text):  # метка «Обмен» вместо цены отказа в тексте не отменяет
            return Offer(NO)
        if marked:
            return Offer(YES, anything=True)
        return Offer(SHOP) if trade_in or clerk else Offer()
    old = re.search(r"\bстар\w+", wants, re.I) and trade_in
    if business or clerk or old or _STORE.search(text) or re.fullmatch(r"нов\w*", wants, re.I):  # зачёт в магазине, а не обмен вещами
        return Offer(SHOP, quote=quote[:MAX_WANTS])
    # условия ищем во фразе об обмене и в следующей: «Обмен. Доплата с вас»
    near = " . ".join(text[a:doc.phrase(min(len(text), b + 2))[1]] for a, b in spans)
    pay, amount, currency = _surcharge(near)
    own = title[:cut.start()] if (cut := _ROOT.search(title)) and cut.start() else title
    if _ALL.match(wants) or _YOURS.match(wants) or (match.generation(own) and not re.search(r"\d\s*(?:gb|tb|гб|тб)", wants, re.I) and all(
            match.generation(x) == match.generation(own) and match.variant(x) == match.variant(own) for x in _SPLIT.split(wants) if x)):
        wants = ""  # «на что угодно», «на ваше устройство» и повтор своего названия ничего не уточняют
    anything = not wants or bool(_ANY.search(near))
    strict = strict or bool(_STRICT.search(near))
    return Offer(YES, wants, anything and not (strict and wants), strict, pay, amount, currency, " ".join(quote.split())[:MAX_WANTS])


# --- подходит ли моя вещь -------------------------------------------------
KINDS = {name: re.compile(rx, re.I) for name, rx in {
    "phone": r"телефон|смартфон|\bтел\b|iphone|айфон|galaxy\s*(?:s|a|z|note)|самсунг|samsung(?!\s*(?:tab|buds|watch|qled|tv))|redmi|xiaomi|сяоми|ксиоми|\bpoco\b|honor|хонор|huawei|хуавей|pixel|пиксель|realme|infinix|tecno|айфн|флагман|андроид|android|\bvivo\b|oppo|oneplus|telefon|smartphone",
    "tablet": r"ipad|айпад|планшет|galaxy\s*tab|planshet|tablet",
    "watch": r"\bчас(?:ы|ов)\b|apple\s*watch|galaxy\s*watch|garmin|soat\b",
    "ears": r"наушник|airpods|аирподс|эйрподс|galaxy\s*buds|quloqchin|headphone",
    "laptop": r"ноутбук|ноут\b|macbook|макбук|noutbuk|laptop|ультрабук|thinkpad",
    "console": r"приставк|консол|playstation|\bps\s?[345]\b|\bпс\s?[345]\b|xbox|иксбокс|nintendo|нинтендо|switch|steam\s*deck|стим\s*дек|pristavka",
    "gpu": r"видеокарт|\brtx\b|\bgtx\b|\brx\s?\d{3,4}|videokarta",
    "pc": r"\bпк\b|компьютер|системн\w+\s+блок|\bкомп\b|kompyuter|\bpc\b|imac",
    "tv": r"телевизор|\btv\b|televizor", "camera": r"фотоаппарат|камер[ауы]\b|canon|nikon|sony\s*a\d|fujifilm|gopro",
    "bike": r"велосипед|велик\b|velosiped|bicycle|bike\b", "scooter": r"самокат|samokat|scooter", "moto": r"мотоцикл|скутер|мопед|питбайк|moto(?:cicl|r)",
    "washer": r"стиральн|стиралк|\bkir\s+(?:yuv\w*\s+)?m[ao]shin|\bкир\s+(?:юв\w*\s+)?м[ао]шин", "dishwasher": r"посудомо", "sewing": r"швейн\w*\s+маш|tikuv\w*\s+m[ao]shin",
    "gamepad": r"джойстик|геймпад|gamepad|joysti[ck]|dualsense|dualshock|дуал\s?сенс|дуал\s?шок",
    "shoes": r"кроссовк|\bкроссы\b|\bкеды\b|krossovk|sneakers|ботин(?:ки|ок)|туфл",
    "car": r"\bавто\b|автомоб|авто?машин|(?<!\w)машин[ауыо]й?\b(?!\s+для)|\bкроссовер|\bвнедорожник|\bджип\b|электромобил|электрокар|\b[ao]vto\b|mashina|\bваз\b",
    "home": r"квартир|\bдом\b|участок|участк|kvartira|uchastka|\buy\b|hovli|\d\s*-?\s*(?:х\s*)?-?\s*комн|\d\s*xonali|тр[её]шк[аиу]\b"}.items()}
_MACHINE = re.compile(r"(?:стирал\w*|посудомо\w*|швейн\w*|сушильн\w*|гладильн\w*|вязальн\w*|поломоечн\w*|кофе\w*|игрушечн\w*|детск\w*|kir\s+(?:yuv\w*\s+)?|кир\s+(?:юв\w*\s+)?|tikuv\w*)[\s-]*(?=м[ао]шин|m[ao]shin)(?:м[ао]шин|m[ao]shin)\w*", re.I)
_SUV = re.compile(r"кроссовер|внедорожник|\bджип\b|\bsuv\b", re.I)
_SUVS = {"tracker", "captiva", "equinox", "tahoe", "traverse", "sportage", "sorento", "tucson", "creta", "tiggo", "prado", "highlander", "tiguan", "monjaro", "haval", "niva"}
_ELECTRIC = re.compile(r"электромобил|электрокар|elektromobil", re.I)
_ELECTRICS = re.compile(r"\bbyd\b|\bбид\b|tesla|тесла|leapmotor|zeekr|\bnio\b|электро|elektro|\bev\b", re.I)
BRANDS = {name: re.compile(rx, re.I) for name, rx in {
    "apple": r"apple|iphone|айфон|айфн|macbook|макбук|ipad|айпад|airpods|imac|\bэпл\b|яблок", "samsung": r"samsung|самсунг|galaxy|\bfold\b|\bflip\b", "xiaomi": r"xiaomi|сяоми|ксиоми|redmi|\bpoco\b",
    "huawei": r"huawei|хуавей|honor|хонор", "google": r"pixel|пиксель", "sony": r"playstation|\bps\s?\d|\bпс\s?\d|sony", "xbox": r"xbox|иксбокс", "nintendo": r"nintendo|нинтендо|switch", "dyson": r"dyson|дайсон", "bbk": r"\bvivo\b|oppo|oneplus|realme|\biqoo\b", "canon": r"canon|(?<!\w)[кк]анон\b|кэнон|кенон", "nikon": r"nikon|никон", "nike": r"\bnike\b|(?<!\w)найк\w*", "adidas": r"adidas|адидас",
    **{name: name for name in ("nokia", "motorola", "infinix", "tecno", "asus", "lenovo", "acer")}, "zte": r"\bzte\b", "nothing": r"nothing\s*phone", "hp": r"\bhp\b", "msi": r"\bmsi\b"}.items()}
_VAGUE = re.compile(r"устройств|аппарат|гаджет|девайс|что[\s-]*то|техник|вещь|вещи|вариант", re.I)
GAME = re.compile(r"\bигр(?:а|ы|у|ами|ой)?\b|\bдиск\w*|\bgames?\b", re.I)
_NEWER = re.compile(r"(?<!не )\b(?:выше|новее|старше|лучше)\b|\bне\s+(?:ниже|младше|старше|хуже)\b|\b(?:от|начиная\s+с|минимум)\s+(?:\w+\s+)?\d{1,4}\b(?!\s*(?:тыс|млн|к\b|гб|gb|\$))|yuqori|юкори|юқори"
                    r"|(?:dan|дан)\s+(?:baland|katta|kuchli|tepa|yuqor)|or\s+(?:newer|better|higher|above)|\+\s*$", re.I)
# «айфон не ниже 13» и «айфон от 13»: без этих слов модель читается как обычно
_FLOOR = re.compile(r"\b(?:не\s+(?:ниже|младше|старше|хуже)(?:\s+чем)?|от|начиная\s+с|минимум)\s+(?=(?:\w+\s+)?\w?\d)", re.I)
_CODE = re.compile(r"[a-z]+\d|\d+[a-z]|^(?:rtx|gtx|rx|gt|i\d|r\d)\b")


def named(rules: dict[str, re.Pattern[str]], text: str) -> set[str]:
    if rules is not KINDS:
        return {name for name, rx in rules.items() if rx.search(text)}
    found = {name for name, rx in rules.items() if rx.search(_MACHINE.sub(" ", text) if name == "car" else text)}
    if is_car(text):
        found.add("car")
    if {"gamepad", "console"} <= found:  # «PS5 и два джойстика» это приставка, «джойстик для PS5» это джойстик
        first = min(("gamepad", "console"), key=lambda name: rules[name].search(text).start())  # type: ignore[union-attr]
        found -= {"gamepad", "console"} - {first}
    return found


def _number(generation: str) -> tuple[str, int]:
    family, _, model = generation.partition(":")
    digits = re.search(r"\d+", model)
    return family, int(digits[0]) if digits else 0


_YEAR = re.compile(r"(?<!\d)(19[89]\d|20[0-3]\d)(?!\d)")
_ROOMS = re.compile(r"\b(\d) комнатная\b")
_BIG_FLAT = re.compile(r"тр[её]шк[аиу]\b", re.I)
_ADJECTIVE = re.compile(r"(?:ую|юю|ий|ый|ой|ая|яя|ое|ее|ие|ые|ого|его|ых|их)$")


def _car(piece: str, mine: str, newer: bool) -> str:
    """Машина против машины: модель, поколение, год. «Камри 70» и Camry 50 это разные машины."""
    if "car" not in named(KINDS, mine):
        return OTHER
    asked, have = norm_text(piece).split(), norm_text(mine).split()
    models = set().union(*CARS.values())
    want_models, own_models = [w for w in asked if w in models], {w for w in have if w in models}
    makers = {w for w in asked if w in CARS}
    if want_models:
        if not own_models & set(want_models):
            return CLOSE
        model = next(w for w in want_models if w in own_models)
        index = [next((int(x) for x in words[words.index(model) + 1:][:1] if re.fullmatch(r"\d{1,2}", x)), 0) for words in (asked, have)]
        if all(index) and index[0] != index[1]:
            return FITS if newer and index[1] > index[0] else CLOSE
    elif makers:
        if not any(maker in have or CARS[maker] & own_models for maker in makers):
            return OTHER
    elif _ELECTRIC.search(piece):
        return FITS if _ELECTRICS.search(mine) else OTHER
    elif _SUV.search(piece):
        return FITS if own_models & _SUVS or "haval" in have or _SUV.search(mine) else OTHER
    years, own_year = [int(y) for y in _YEAR.findall(piece)], _YEAR.search(mine)
    if years and own_year:
        year = int(own_year[1])
        if newer and year < min(years) or not newer and not min(years) - (len(years) == 1) <= year <= max(years) + (len(years) == 1):
            return CLOSE
        return EXACT if want_models else FITS
    return EXACT if want_models and not years else FITS


def _flat(piece: str, mine: str) -> str:
    """Квартира против квартиры: сверяем число комнат, если его назвали."""
    if "home" not in named(KINDS, mine):
        return OTHER
    want, have = (_ROOMS.search(norm_text(_BIG_FLAT.sub("3 комнатная квартира", x))) for x in (piece, mine))
    if not want or not have:
        return FITS
    return EXACT if want[1] == have[1] else CLOSE


def _words(piece: str, mine: str) -> str:
    """Вещь вне списков: «куртку» и «Куртка зимняя» это одно слово в разных падежах."""
    words, own = [w for w in norm_text(piece).split() if len(w) > 2], norm_text(mine)
    hits = [w for w in words if word_rx(w).search(own)]
    if words and len(hits) == len(words):
        return EXACT
    return FITS if any(len(w) > 3 and not _ADJECTIVE.search(w) and not w.isdigit() for w in hits) else OTHER


def _piece(piece: str, mine: str, newer: bool) -> str:
    """Одно желание против моей вещи."""
    if _ALL.match(piece):
        return ANY
    piece = _FLOOR.sub("", piece)
    mine_gen, asked_gen = match.generation(mine), match.generation(piece)
    kinds, brands = named(KINDS, piece), named(BRANDS, piece)
    if asked_gen:
        (family, want), (own, have) = _number(asked_gen), _number(mine_gen)
        if family != own:
            return OTHER
        lines = [re.sub(r"[\d:]", "", gen.partition(":")[2]) for gen in (asked_gen, mine_gen)]
        if all(lines) and lines[0] != lines[1]:
            return CLOSE  # Galaxy S23 и A23
        better = match.variant(piece) <= match.variant(mine) and editions.marks(piece) == editions.marks(mine)  # просят 13, а у меня 13 Pro: тем более
        if want == have:
            return EXACT if better else CLOSE
        return (FITS if have > want else OTHER) if newer else CLOSE  # «15 и новее», а у меня 13
    if "car" in kinds:
        return _car(piece, mine, newer)
    if "home" in kinds:
        return _flat(piece, mine)
    wanted = goods.key(piece)
    if any(_CODE.search(part) for part in wanted):
        if goods.same(mine, goods.squash(mine), wanted):
            return EXACT
        return CLOSE if kinds & named(KINDS, mine) else OTHER
    if _VAGUE.search(piece) and not brands and not kinds:
        return ANY
    if brands:
        same = brands & named(BRANDS, mine) and (not kinds or kinds & named(KINDS, mine))
        return FITS if same else OTHER
    if kinds:
        return FITS if kinds & named(KINDS, mine) else OTHER
    return _words(piece, mine)


_SHORT = re.compile(r"\W*(\d{1,2})\b(?!\s*(?:гб|gb|тб|tb|тыс|млн|mln|ming|комн|xona|-\s*к))", re.I)
_GALAXY = re.compile(r"\W*(?:[sсaа]\s?\d{2}|z\s?(?:fold|flip)|(?:fold|flip)\b)", re.I)
_IPHONES = range(11, 19)


def _family(piece: str, family: str) -> str:
    """«13 pro» в объявлении об iPhone это iPhone 13 Pro, а в объявлении о Galaxy S21 тоже: таких Galaxy нет."""
    if match.generation(piece) or named(BRANDS, piece):
        return piece
    if _GALAXY.match(piece):
        return f"samsung {piece.strip()}"
    short = _SHORT.match(_FLOOR.sub("", piece))
    if not short or named(KINDS, piece):
        return piece
    if int(short[1]) in _IPHONES and (family == "samsung" or (family in ("", "playstation", "macbook") and match.variant(f"iphone {piece}"))):
        family = "iphone"
    return f"{family} {piece.strip()}" if family else piece


@lru_cache(maxsize=20000)
def fit(offer: Offer, mine: str, own: str = "") -> str:
    """Насколько моя вещь подходит под желание продавца. own: что меняет он сам («iPhone 12 на 13 Pro»)."""
    if offer.stance != YES:
        return ""
    if GAME.search(offer.wants) and not GAME.search(mine):
        return OTHER  # «обмен игр PS5»: приставка им не нужна
    if not offer.wants:
        return ANY
    family = _number(match.generation(own))[0]
    newer, best = bool(_NEWER.search(offer.wants)), ANY if offer.anything else OTHER
    for piece in filter(None, _SPLIT.split(offer.wants)):
        full = _family(piece, family)
        family = _number(match.generation(full))[0] or family  # «iPhone 13, 14 pro»: второе тоже iPhone
        best = min(best, _piece(full, mine, newer), key=LEVELS.index)
    return best

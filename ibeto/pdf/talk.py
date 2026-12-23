"""What kind of thing was said: "stop", a courtesy, a sentence that is not finished, a question for references. Fixed lists."""
import re

STOP = {"stop", "stop it", "stop talking", "stop speaking", "wait", "wait a moment", "wait a minute", "one moment", "hold on", "shut up", "be quiet", "quiet", "enough", "halt", "stopp", "ruhe", "genug", "arrête", "arrêtez", "silence", "ça suffit",
        "para", "espera", "un momento", "basta", "warte", "moment", "attends", "attendez", "aspetta", "silencio", "cállate", "pare", "chega", "fermati", "silenzio", "止めて", "やめて", "ストップ", "停", "停下"}
SOFTENERS = {"please", "okay", "ok", "all right", "alright", "yes", "yeah", "no", "now", "hey", "oh", "sorry", "just", "thank you", "thanks", "that's enough",
             "por favor", "ya", "vale", "gracias", "bitte", "jetzt", "danke", "s'il te plaît", "s'il vous plaît", "merci", "per favore"}  # beside a "stop"
# One or two words that ask for something. Any others heard over an answer are taken for a badly heard scrap of it.
ASKS = {"go on", "continue", "more", "explain", "explain more", "explain that", "next question", "speak slower", "slower", "louder", "repeat", "repeat that",
        "say again", "again please", "go back", "sigue", "continúa", "más", "explica más", "más despacio", "weiter", "mehr", "langsamer", "plus lentement"}
COURTESY = {"hello", "hi", "hey", "hi there", "hello there", "hey there", "how's it going", "how is it going", "how have you been", "and how are you",
            "nice to meet you", "nice to meet you too", "good to see you", "how's it going today", "i'm doing great", "i'm very well", "not bad", "so", "oh", "today",
            "thank you so much", "thanks for your help", "thank you for your help", "that's all", "i'm doing well", "i'm well", "very well", "good", "all right", "alright",
            "good morning", "good afternoon", "good evening", "how are you", "how are you doing", "how are you doing today",
            "how are you today", "i'm fine", "i'm good", "fine", "and you", "thank you", "thank you very much", "thanks", "thanks a lot", "many thanks",
            "oh well", "well", "okay", "ok", "yeah", "yes", "great", "perfect", "bye", "goodbye", "see you", "good night", "you're welcome", "can you hear me",
            "hola", "buenos días", "buenas tardes", "buenas noches", "cómo estás", "qué tal", "bien", "muy bien", "y tú", "gracias", "muchas gracias",
            "cómo te va", "cómo estás hoy",  "cómo está", "qué tal estás", "todo bien", "estoy bien", "vale", "sí", "adiós", "hasta luego", "de nada",
            "hallo", "guten morgen", "guten tag", "guten abend", "wie geht's", "wie geht es ihnen", "mir geht es gut", "wie geht es dir", "wie geht es dir heute", "gut", "und dir", "danke", "danke schön",
            "vielen dank", "ja", "tschüss", "auf wiedersehen",
            "bonjour", "salut", "bonsoir", "ça va", "comment ça va", "comment vas tu", "comment allez vous", "je vais bien", "bien et toi", "merci", "merci beaucoup", "oui", "au revoir",
            "ciao", "buongiorno", "come stai", "come va", "grazie", "olá", "bom dia", "tudo bem", "obrigado", "obrigada",
            "こんにちは", "おはよう", "おはようございます", "こんばんは", "お元気ですか", "ありがとう", "ありがとうございます", "はい", "さようなら"}
# What Whisper writes for a hum, a breath or a cough, as sure as of real words (its own figures cannot tell; tried 2026-12-23). Hands-free, these alone
# are taken for nothing: a real "thank you" gets no answer, which is no loss.
NOTHING = {"thank you", "thank you very much", "thanks for watching", "thank you for watching", "you", "bye", "amen", "obrigado", "gracias", "merci", "danke",
           "mm", "mhm", "hm", "hmm", "hum", "um", "uh", "ah", "aw", "aww", "oh", "ご視聴ありがとうございました", "ありがとうございました"}
# Nobody ends a question with these. Some may ("what is it about?" is not one of them), and then the answer only comes a little later.
OPEN_END = set("""the a an and or but of to with from if because that which is are was were my your this's what's i'm it's very um uh so
el la los las un una y o pero de con si porque que es son era mi tu muy eh al del
der die das ein eine und oder aber von mit wenn weil dass ist sind war mein dein sehr äh
le les une et ou mais avec si parce que est sont était mon ton très euh du des au""".split())


def words(text: str) -> list[str]:
    """Words in small letters; Japanese and Chinese, which put no spaces, character by character."""
    cjk = r"\u3040-\u30ff\u4e00-\u9fff"
    return re.findall(rf"[{cjk}]|[^\W{cjk}]+(?:'[^\W{cjk}]+)*", text.lower().replace("’", "'"))


def _plain(text: str) -> str:
    return " ".join(words(text))


STOP, SOFTENERS, ASKS, COURTESY, NOTHING = ({_plain(s) for s in group} for group in (STOP, SOFTENERS, ASKS, COURTESY, NOTHING))


def _chain(phrases: set[str]) -> str:
    return rf"(?:(?:{'|'.join(map(re.escape, sorted(phrases, key=len, reverse=True)))})(?: |$))"


_STOPS = re.compile(rf"{_chain(SOFTENERS)}*{_chain(STOP)}{_chain(STOP | SOFTENERS)}*")
_COURTESIES = re.compile(_chain(COURTESY) + "+")
# "Other sources of risk", "who else should work on it" and "the reference group" ask about the document itself.
_OTHER = r"other|another|more|further|similar|related|else"
_WORKS = r"(?:stud(?:y|ies)|papers?|articles?|books?|authors?|literature|researchers|publications?|(?:works|sources?)(?!\ (?:of|for|on|in|to|at|that|which)\b))"
_REFERENCES = re.compile(rf"""
    \breferences\b | \b(?:any|{_OTHER})\ reference\b | \breference\ list\b | \bbibliogra | \b(?:cites?|cited|citations?)\b
    | \b(?:related|similar)\ work\b
    | \bfurther\ reading\b | \bread\ (?:more|next)\b | \bread\ .{{0,30}}\bnext\b
    | \b(?:{_OTHER})\ (?:\w+\ )?{_WORKS}\b | \b(?:who|anyone|anybody|someone|somebody)\ else\b.{{0,40}}\b(?:wr[io]t|studied|publish|f[io]u?nd|said|says|argu|agree)
    | \breferencias\b | \b(?:otra|alguna)\ referencia\b | (?<!\bla\ )(?<!\buna\ )\bcita\b | \b(?:citan|citad[oa]s?|citas)\b
    | \b(?:otr[oa]s?|más)\ (?:estudios?|art[ií]culos?|autor(?:es)?|libros?|trabajos?|fuentes?(?!\ de)|obras?(?!\ de))\b | \bleer\ más\b
    | \breferenzen\b | \bliteratur(?:verzeichnis|angaben|liste|\ (?:dazu|zu|zum)\b) | \bquellen(?:angaben|verzeichnis)?\b(?!\ (?:de[rs]|von|für)\b) | \bzitiert
    | \b(?:andere|weitere|ähnliche)n?\ (?:studien|arbeiten|artikel|autoren|bücher|literatur)\b
    | \bréférences\b | \bautre\ référence\b | \b(?:citent?|citée?s?)\b | \bautres\ (?:études|articles|auteurs|livres|travaux|sources(?!\ de))\b | \ben\ lire\ plus\b
    | \briferimenti\b | \baltri\ (?:studi|articoli|autori|libri)\b | \breferências\b | \boutros\ (?:estudos|artigos|autores|livros)\b
    | 参考文献 | 引用 | 他の(?:論文|研究|文献)""", re.IGNORECASE | re.VERBOSE)


def is_stop(heard: str) -> bool:
    """ "Stop.", "Okay, stop please." """
    return bool(_STOPS.fullmatch(_plain(heard)))


def is_asking(heard: str) -> bool:
    """ "Go on.": short, but no scrap of an answer."""
    return _plain(heard) in ASKS


def is_nothing(heard: str) -> bool:
    return _plain(heard) in NOTHING


def is_courtesy(said: str) -> bool:
    """Only greetings, thanks and the like, one or several, with or without commas: nothing that the document could answer."""
    return bool(_COURTESIES.fullmatch(_plain(said)))


def asks_for_references(said: str) -> bool:
    """ "Do you have any other reference?", "who else wrote about it?": the document's own list of references may answer."""
    return bool(_REFERENCES.search(said))


def is_unfinished(heard: str) -> bool:
    """ "Can you tell me what is?": the speaker is looking for the next word."""
    said = words(heard)
    return len(said) > 1 and (said[-1] in OPEN_END or heard.rstrip().endswith(("...", "…", ",")))

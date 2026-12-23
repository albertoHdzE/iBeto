"""What kind of thing was said: "stop", a courtesy, or a sentence that is not finished. Fixed lists, whole sentences only."""
import re

STOP = {"stop", "stop it", "be quiet", "quiet", "enough", "halt", "stopp", "ruhe", "genug", "arrête", "arrêtez", "silence", "ça suffit",
        "para", "basta", "silencio", "cállate", "pare", "chega", "fermati", "silenzio", "止めて", "やめて", "ストップ", "停", "停下"}
COURTESY = {"hello", "hi", "hey", "good morning", "good afternoon", "good evening", "how are you", "how are you doing", "how are you doing today",
            "how are you today", "i'm fine", "i'm good", "fine", "and you", "thank you", "thank you very much", "thanks", "thanks a lot", "many thanks",
            "oh well", "well", "okay", "ok", "yeah", "yes", "great", "perfect", "bye", "goodbye", "see you", "good night", "you're welcome", "can you hear me",
            "hola", "buenos días", "buenas tardes", "buenas noches", "cómo estás", "qué tal", "bien", "muy bien", "y tú", "gracias", "muchas gracias",
            "vale", "sí", "adiós", "hasta luego", "de nada",
            "hallo", "guten morgen", "guten tag", "guten abend", "wie geht's", "wie geht es dir", "gut", "und dir", "danke", "danke schön",
            "vielen dank", "ja", "tschüss", "auf wiedersehen",
            "bonjour", "salut", "bonsoir", "ça va", "comment ça va", "comment vas tu", "bien et toi", "merci", "merci beaucoup", "oui", "au revoir",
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


STOP, COURTESY, NOTHING = ({_plain(s) for s in group} for group in (STOP, COURTESY, NOTHING))


def is_stop(heard: str) -> bool:
    return _plain(heard) in STOP


def is_nothing(heard: str) -> bool:
    return _plain(heard) in NOTHING


def is_courtesy(said: str) -> bool:
    """Only greetings, thanks and the like: nothing that the document could answer."""
    parts = [p for p in map(_plain, re.split(r"[.,!?¡¿;。、！？]", said)) if p]
    return bool(parts) and all(p in COURTESY for p in parts)


def is_unfinished(heard: str) -> bool:
    """ "Can you tell me what is?": the speaker is looking for the next word."""
    said = words(heard)
    return len(said) > 1 and (said[-1] in OPEN_END or heard.rstrip().endswith(("...", "…", ",")))

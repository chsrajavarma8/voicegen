"""Text front end: Telugu Unicode, numbers, dates, currency, punctuation, sentence splitting, language checks."""

from voicegen.text import normalize, split_sentences, validate_text
from voicegen.text.numbers_te import integer_to_words


def test_telugu_numbers():
    assert integer_to_words(0) == "సున్నా"
    assert integer_to_words(15) == "పదిహేను"
    assert integer_to_words(45) == "నలభై ఐదు"
    assert integer_to_words(100) == "వంద"
    assert integer_to_words(101) == "నూట ఒకటి"
    assert integer_to_words(250) == "రెండు వందల యాభై"
    assert integer_to_words(300) == "మూడు వందలు"
    assert integer_to_words(1000) == "వెయ్యి"
    assert integer_to_words(2500) == "రెండు వేల ఐదు వందలు"
    assert integer_to_words(100000) == "లక్ష"
    assert integer_to_words(125000) == "లక్ష ఇరవై ఐదు వేలు"
    assert integer_to_words(20000000) == "రెండు కోట్లు"


def test_telugu_digits_and_currency():
    assert normalize("౧౨౩ పుస్తకాలు", "te") == "నూట ఇరవై మూడు పుస్తకాలు"
    assert normalize("నా దగ్గర ₹250 ఉంది.", "te") == "నా దగ్గర రెండు వందల యాభై రూపాయలు ఉంది."
    out = normalize("ధర ₹1,25,000.50", "te")
    assert "లక్ష ఇరవై ఐదు వేల రూపాయల" in out and "యాభై పైసలు" in out
    assert normalize("₹1", "te") == "ఒక రూపాయి"


def test_dates_times_percent():
    assert normalize("15/08/2024", "te") == "ఆగస్టు పదిహేను, రెండు వేల ఇరవై నాలుగు"
    assert normalize("10:30", "te") == "పది గంటల ముప్పై నిమిషాలు"
    assert normalize("45%", "te") == "నలభై ఐదు శాతం"
    assert normalize("2024-03-05", "en") == "March fifth, twenty twenty-four"
    assert normalize("5:05 pm", "en") == "five oh five P M"
    assert normalize("99.5%", "en") == "ninety-nine point five percent"


def test_english_numbers_currency_phone():
    assert normalize("$12.99", "en") == "twelve dollars and ninety-nine cents"
    assert normalize("Rs. 1,250", "en") == "one thousand two hundred and fifty rupees"
    assert normalize("Call 9876543210", "en") == "Call nine eight seven six five four three two one zero"
    assert normalize("the 3rd item", "en") == "the third item"
    assert normalize("Dr. Rao", "en") == "Doctor Rao"


def test_mixed_text_keeps_both_scripts():
    out = normalize("Meeting 10:30 కి ఉంది. Please come.", "te")
    assert "Meeting" in out and "పది గంటల ముప్పై నిమిషాలు" in out and "Please come." in out


def test_punctuation_and_symbols():
    out = normalize("Hello… “world” — test 😀 & more", "en")
    assert "😀" not in out and "and" in out and "..." in out


def test_sentence_splitting():
    s = split_sentences("Dr. Rao came. He said 3.5 is fine! నేను వస్తాను. సరే?\n\nNew para here.")
    assert [x.text for x in s] == ["Dr. Rao came.", "He said 3.5 is fine!", "నేను వస్తాను.", "సరే?", "New para here."]
    assert s[3].paragraph_end and not s[4].paragraph_end


def test_long_sentence_is_split():
    long = "ఇది ఒక పొడవైన వాక్యం, " * 40
    parts = split_sentences(long, max_chars=120)
    assert len(parts) > 1 and all(len(p.text) <= 120 for p in parts)


def test_validation():
    v = validate_text("నమస్కారం hello", "te", ["te", "en"])
    assert v.ok
    v = validate_text("வணக்கம்", "te", ["te", "en"])
    assert not v.ok and "unsupported script" in v.errors[0]
    v = validate_text("नमस्ते", "en", ["te", "en"])
    assert not v.ok and "cannot speak" in v.errors[0]
    v = validate_text("Hello", "hi", ["te", "en"])
    assert not v.ok and "does not speak Hindi" in v.errors[0]
    v = validate_text("Hello", "xx", ["te", "en"])
    assert not v.ok and "Unsupported language" in v.errors[0]
    v = validate_text("Bonjour", "fr", ["te", "en"])
    assert not v.ok and "does not speak French" in v.errors[0]
    v = validate_text("Привет, мир", "ru", ["ru"])
    assert v.ok
    v = validate_text("Привет", "de", ["de"])
    assert not v.ok and "cannot speak" in v.errors[0]
    v = validate_text("   ", "te", ["te", "en"])
    assert not v.ok


def test_hindi_numbers_left_for_espeak():
    assert normalize("₹250", "hi") == "250 रुपये"
    assert normalize("15/08/2024", "hi") == "15 अगस्त 2024"
    assert normalize("10:30", "hi") == "10 बजकर 30 मिनट"
    assert normalize("9876543210", "hi") == "9 8 7 6 5 4 3 2 1 0"


def test_pronunciation_options():
    from voicegen.text import apply_lexicon

    assert (
        apply_lexicon("I use SQL and sql daily", [{"word": "sql", "say": "sequel"}]) == "I use sequel and sequel daily"
    )
    assert apply_lexicon("nosql stays", [{"word": "sql", "say": "sequel"}]) == "nosql stays"
    assert normalize("Room 2024", "en", number_mode="digits") == "Room two zero two four"
    assert normalize("NASA and the FBI", "en", spell_acronyms=True) == "N A S A and the F B I"
    assert normalize("Room 2024", "en") == "Room two thousand and twenty-four"


def test_generic_language_keeps_digits_for_espeak():
    assert normalize("Ich habe 25 Äpfel 😀", "de") == "Ich habe 25 Äpfel"
    assert normalize("Code 4711", "de", number_mode="digits") == "Code 4 7 1 1"

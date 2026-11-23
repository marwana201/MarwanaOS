"""Tests for MARWANA AI Conversation Intelligence and Intent Recognition."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.intent_recognizer import (
    SocialIntent,
    classify_social_intent,
    has_substantive_content,
)


def test_empty_and_unknown():
    assert classify_social_intent("") is None
    assert classify_social_intent("   ") is None
    assert classify_social_intent("\n\t") is None
    assert classify_social_intent("Wat is de hoofdstad van Frankrijk?") is None
    assert classify_social_intent("Vertel over de geschiedenis van Amsterdam") is None
    assert classify_social_intent("Dit is een willekeurige zin zonder intentie") is None


def test_supported_social_intents():
    # Greetings
    for text in ["Hallo", "Hallo!", "Hoi", "HOI!", "Goedemorgen", "Goeiemorgen!", "Goedenavond", "Hey daar", "Ha marwana", "heey"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected greeting for '{text}'"
        assert match.intent == SocialIntent.GREETING
        assert len(match.response) > 0

    # Thanks
    for text in ["Bedankt", "Dankjewel!", "dankje", "Hartelijk dank", "Super bedankt!", "Thanks", "thx", "Dank u wel"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected thanks for '{text}'"
        assert match.intent == SocialIntent.THANKS
        assert len(match.response) > 0

    # Farewell
    for text in ["Doei", "Dag dag", "Tot ziens!", "Tot later", "Fijne dag nog", "Fijne avond", "Tot morgen"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected farewell for '{text}'"
        assert match.intent == SocialIntent.FAREWELL
        assert len(match.response) > 0

    # Confirmation
    for text in ["Oké", "oke", "Prima!", "Is goed", "Top!", "Akkoord", "Klopt", "Begrepen", "Helder", "Duidelijk"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected confirmation for '{text}'"
        assert match.intent == SocialIntent.CONFIRMATION
        assert len(match.response) > 0

    # Apology
    for text in ["Sorry", "Sorry!", "Het spijt me", "Excuses", "Pardon", "Mijn fout"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected apology for '{text}'"
        assert match.intent == SocialIntent.APOLOGY
        assert len(match.response) > 0

    # Compliment
    for text in ["Goed gedaan!", "Knap werk", "Wat slim", "Je bent geweldig", "Fijn geholpen", "Helder uitgelegd"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected compliment for '{text}'"
        assert match.intent == SocialIntent.COMPLIMENT
        assert len(match.response) > 0

    # Status Query
    for text in ["Hoe gaat het?", "Hoe is het?", "Alles goed?", "Hoe maakt u het?", "Hoe gaat het met je?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected status query for '{text}'"
        assert match.intent == SocialIntent.STATUS_QUERY
        assert "geen persoonlijke gevoelens" in match.response or "systemen functioneren" in match.response or "paraat" in match.response

    # Identity Query
    for text in ["Wie ben jij?", "Wie ben je?", "Wat ben jij?", "Wat kun je?", "Wat is je naam?", "Stel jezelf eens voor", "Wat is MarwanaOS?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected identity query for '{text}'"
        assert match.intent == SocialIntent.IDENTITY_QUERY
        assert "MARWANA AI" in match.response

    # Creator Query
    for text in ["Wie heeft jou gemaakt?", "Wie is je maker?", "Wie is jouw maker?", "Wie is Marwan Meftah?", "Wie is Marwana20?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected creator query for '{text}'"
        assert match.intent == SocialIntent.CREATOR_QUERY
        assert "Marwan Meftah" in match.response or "Marwana20" in match.response

    # Casual Chat & Boredom
    for text in ["Ik verveel me", "Wat ben je aan het doen?", "Wat doe je nu?", "Ben je er nog?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected casual chat for '{text}'"
        assert match.intent == SocialIntent.CASUAL_CHAT
        assert len(match.response) > 0

    # Humor
    for text in ["Vertel een mop", "Vertel een grap", "Ken je een mop?", "Vertel eens een grapje"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected humor for '{text}'"
        assert match.intent == SocialIntent.HUMOR
        assert len(match.response) > 0

    # Compound Greetings (Greeting + Status or Greeting + Identity)
    for text in ["Hoi, hoe gaat het?", "Hallo, alles goed?", "Hey hoe is het ermee?", "Goedemorgen! Hoe is het?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected status query for '{text}'"
        assert match.intent == SocialIntent.STATUS_QUERY

    for text in ["Hoi wie ben jij?", "Hallo, wat kun je allemaal?"]:
        match = classify_social_intent(text)
        assert match is not None, f"Expected identity query for '{text}'"
        assert match.intent == SocialIntent.IDENTITY_QUERY


def test_strict_anti_false_positives():
    """Substantive questions, math problems, code, or mixed messages MUST NOT be classified as social."""
    substantive_samples = [
        "Bedankt, hoe werkt integreren?",
        "Hoi, kun je deze Python-code uitleggen?",
        "Sorry, maar waarom is mijn berekening fout?",
        "Top, bereken nu de wortel van 144",
        "Hallo, wat is 2 + 2?",
        "Dankje, los op: x^2 - 4 = 0",
        "Hoi! Bereken f(2) als f(x) = 8x + 2",
        "Bedankt voor de uitleg over snijpunten, maar hoe zit het met 3 snijpunten?",
        "Waarom geeft deze integraal een negatief getal?",
        "f(x) = 2x + 1",
        "Wat is de oppervlakte tussen de functies?",
        "import sys; print(sys.version)",
        "Kun je een script schrijven?",
        "Hallo, kun je me helpen met mijn huiswerk wiskunde?",
        "Dankjewel, maar ik snap stap 3 nog niet helemaal",
        "Prima, maar wat als x kleiner is dan 0?",
        "Sorry, ik bedoelde g(x) = 3x in plaats van 2x",
        "Top, geef me nu nog een oefening",
        "Hallo! Waarom is de afgeleide van sin(x) gelijk aan cos(x)?",
    ]

    for sample in substantive_samples:
        assert has_substantive_content(sample), f"Expected substantive flag for '{sample}'"
        result = classify_social_intent(sample)
        assert result is None, f"False positive! '{sample}' was wrongly classified as {result}"


def test_case_and_punctuation_insensitivity():
    assert classify_social_intent("hallo") is not None
    assert classify_social_intent("HALLO!!!") is not None
    assert classify_social_intent("Dankjewel...") is not None
    assert classify_social_intent("Top! :)") is not None
    assert classify_social_intent("   goedemorgen!   ") is not None


def main():
    test_empty_and_unknown()
    test_supported_social_intents()
    test_strict_anti_false_positives()
    test_case_and_punctuation_insensitivity()
    print("All conversation intelligence intent tests passed successfully!")


if __name__ == "__main__":
    main()

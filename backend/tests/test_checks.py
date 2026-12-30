from factlab.checks import code_checks, quote_supported, subject_words
from factlab.textnorm import fk_grade, jaccard, singular, topic_keys


def test_brief_examples_clear():
    subj = subject_words("Wombat", [])
    assert code_checks("Wombats make cube-shaped poo.", subj)["clear"][0]
    assert not code_checks("They have three of them.", subject_words("Octopus", []))["clear"][0]


def test_length_and_one_sentence():
    subj = subject_words("Octopus", [])
    long = "Octopuses " + "really " * 30 + "have three hearts."
    assert not code_checks(long, subj)["clear"][0]
    assert not code_checks("Octopuses have three hearts. They also have blue blood.", subj)["clear"][0]


def test_age_grade():
    plain = "Plants make their own food from sunlight."
    hard = "Entangled particles share one quantum state, so their spin measurements stay correlated at any distance."
    assert fk_grade(plain) < fk_grade(hard)
    assert not code_checks(hard, subject_words("Quantum entanglement", []))["age"][0] if "age" in code_checks(hard, set()) else True


def test_blocklist():
    assert not code_checks("Beer is made from barley.", subject_words("Beer", []))["safe_code"][0]
    assert code_checks("Some mushrooms are poisonous to eat.", subject_words("Mushroom", []))["safe_code"][0]


def test_plurals_and_keys():
    assert singular("volcanoes") == "volcano"
    assert singular("blue whales") == "blue whale"
    assert singular("butterflies") == "butterfly"
    assert "moon" in topic_keys("The Moon")
    assert topic_keys("Octopuses")[1] == "octopus"


def test_near_repeat():
    assert jaccard("Octopuses have three hearts.", "Octopus hearts: three of them.") >= 0.6


def test_quote_supported():
    src = "The octopus has three hearts and blue blood. It lives in the sea."
    assert quote_supported("has three hearts and blue blood", src)
    assert not quote_supported("has five hearts", src)


def test_reproduction_blocked_and_strict_capped():
    from factlab.checks import strict_ok
    assert not code_checks("Male octopuses give sperm to the female and then die.", subject_words("Octopus", []))["safe_code"][0]
    assert not strict_ok("Only blue-ringed octopuses can kill people.")
    assert strict_ok("Octopuses have three hearts.")

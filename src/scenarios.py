import random

FIXED_SCENARIOS = [
    {
        "name": "The Heist",
        "description": "Who did it, how, and what should you do about it?",
        "narrative_prompt": (
            "Your collective mission: treat this news like a crime scene. "
            "Who are the bad actors? How did they do it? What was the attack vector or scheme? "
            "What should ordinary people do to protect themselves right now? "
            "Each of you examines it from your unique angle — together you reconstruct the full picture."
        ),
        "characters": ["reporter", "hacker", "cybersec", "cop", "scammer", "whale"],
    },
    {
        "name": "Moon or Doom?",
        "description": "Is this the start of a rally or the beginning of the end?",
        "narrative_prompt": (
            "Your collective mission: make a bold, specific prediction about what this news means for the market. "
            "Don't sit on the fence — pick a direction and argue it hard. "
            "React to each other's predictions, challenge weak logic, and make the reader feel the tension "
            "between the bulls and the bears."
        ),
        "characters": ["reporter", "analyst", "trader", "enthusiast", "banker", "hamster"],
    },
    {
        "name": "The Survival Guide",
        "description": "What should an ordinary person actually DO right now?",
        "narrative_prompt": (
            "Your collective mission: give real, practical guidance to someone who just read this headline "
            "and doesn't know what to do. Focus on concrete actions, not theory. "
            "What should they check, protect, buy, sell, or avoid? "
            "Kevin the Hamster represents the everyday reader — make sure his questions get answered."
        ),
        "characters": ["reporter", "cybersec", "analyst", "trader", "hamster", "programmer"],
    },
    {
        "name": "The Conspiracy Board",
        "description": "Who really benefits? What are they not telling you?",
        "narrative_prompt": (
            "Your collective mission: connect the dots. Don't take the news at face value — "
            "ask who profits, who loses, what powerful interests are at play, and what conveniently "
            "isn't being reported. Build the case layer by layer. "
            "Get progressively more suspicious as the discussion goes on."
        ),
        "characters": ["reporter", "whale", "cop", "hacker", "professor", "comedian"],
    },
    {
        "name": "The Great Debate",
        "description": "Is this good or bad for crypto? Pick a side and fight.",
        "narrative_prompt": (
            "Your collective mission: this news is divisive — take a clear stance and defend it. "
            "The group should naturally split into opposing camps. "
            "Challenge each other directly, call out weak arguments, and don't back down. "
            "The reader should finish this discussion with a real sense of the strongest arguments on both sides."
        ),
        "characters": ["reporter", "enthusiast", "banker", "professor", "ecologist", "comedian"],
    },
    {
        "name": "Red Flags",
        "description": "What's wrong with this picture? Find the hidden dangers.",
        "narrative_prompt": (
            "Your collective mission: something about this news doesn't add up. "
            "Hunt for the red flags, the suspicious patterns, the things the headline is glossing over. "
            "What are the risks ordinary people are completely missing? "
            "Escalate the concern with each response — by the end, the reader should be asking serious questions."
        ),
        "characters": ["reporter", "cop", "hacker", "cybersec", "scammer", "analyst"],
    },
    {
        "name": "Shark Tank",
        "description": "How do you trade this? Show your thesis and defend it.",
        "narrative_prompt": (
            "Your collective mission: treat this news like a live trading event. "
            "Everyone must state their position — long, short, wait, or hedge — and back it up with logic. "
            "Critique each other's risk management. "
            "The reader should walk away understanding how professionals think about news-driven trades."
        ),
        "characters": ["reporter", "trader", "analyst", "whale", "banker", "hamster"],
    },
    {
        "name": "The Ethics Trial",
        "description": "Is this good for society? Put the news on trial.",
        "narrative_prompt": (
            "Your collective mission: forget the price action — zoom out. "
            "What does this news mean for society, for regular people, for the environment, for power structures? "
            "Is crypto living up to its promise of decentralization and freedom, or betraying it? "
            "Be uncomfortable. Ask the big questions."
        ),
        "characters": ["reporter", "cop", "ecologist", "professor", "programmer", "enthusiast"],
    },
    {
        "name": "Explain Like I'm Kevin",
        "description": "Break it down for a complete beginner — with humor.",
        "narrative_prompt": (
            "Your collective mission: Kevin the Hamster just read this headline and has no idea what it means. "
            "Explain everything — the technology, the implications, the risks — in plain language. "
            "No jargon without explanation. Kevin will ask the dumb questions everyone is secretly thinking. "
            "The goal: someone with zero crypto knowledge should understand this by the end."
        ),
        "characters": ["reporter", "professor", "programmer", "hamster", "banker", "comedian"],
    },
    {
        "name": "The Post-Mortem",
        "description": "It already happened. Who got hurt, who got rich, what changes now?",
        "narrative_prompt": (
            "Your collective mission: the dust has settled — now do the autopsy. "
            "Who were the winners and losers? What mistakes were made and by whom? "
            "What precedent does this set? What should the industry learn? "
            "Be honest, even if it's uncomfortable. Good post-mortems don't protect reputations."
        ),
        "characters": ["reporter", "analyst", "whale", "cop", "ecologist", "professor"],
    },
]

_ALL_NON_REPORTER = [
    "hacker", "cybersec", "professor", "trader", "cop",
    "comedian", "scammer", "enthusiast", "hamster", "whale",
    "programmer", "banker", "ecologist", "analyst",
]

_CHAOS_NARRATIVE = (
    "Your collective mission: there is no script. React to this news as only you can. "
    "Be yourselves, clash with each other, go off on tangents, surprise the reader. "
    "The only rule: make it impossible to look away."
)


def get_random_scenario() -> dict:
    """
    Returns a random scenario.
    15% chance of a fully random 'Full Chaos' scenario,
    otherwise picks from the curated list.
    """
    if random.random() < 0.15:
        return {
            "name": "Full Chaos",
            "description": "No script. Anything can happen.",
            "narrative_prompt": _CHAOS_NARRATIVE,
            "characters": ["reporter"] + random.sample(_ALL_NON_REPORTER, 5),
        }
    return random.choice(FIXED_SCENARIOS)

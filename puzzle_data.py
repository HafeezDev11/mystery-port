"""Puzzle 2 from the CSC510 group assignment, page 4."""

INTRODUCTION = (
    "There are five ships anchored in a port, arranged in a straight line. Each ship has "
    "a different country of origin, departure time, cargo, chimney colour and destination."
)

POSITIONS = (1, 2, 3, 4, 5)

CATEGORIES = {
    "Country of origin": ("Japanese", "Chinese", "Indian", "Thai", "Malaysian"),
    "Departure time": (
        "five o'clock", "six o'clock", "seven o'clock", "eight o'clock", "nine o'clock"
    ),
    "Cargo": ("coffee", "cocoa", "rice", "corn", "tea"),
    "Chimney colour": ("black", "blue", "green", "red", "white"),
    "Destination": ("Bangkok", "Tokyo", "Singapore", "Seoul", "Jakarta"),
}

# Each question identifies the ship by the country in the target's position.
QUESTIONS = (
    ("Which ship is heading to Jakarta?", ("Destination", "Jakarta")),
    ("Which ship carries tea?", ("Cargo", "tea")),
)

# Each clue has one or more rules that must all hold. A reference is a
# (category, value) pair or a fixed physical position from left to right.
EVIDENCE = (
    (
        "The Japanese ship leaves at six o'clock and carries coffee.",
        (
            ("same", ("Country of origin", "Japanese"), ("Departure time", "six o'clock")),
            ("same", ("Country of origin", "Japanese"), ("Cargo", "coffee")),
        ),
    ),
    (
        "The ship in the middle has a black chimney.",
        (("same", ("Chimney colour", "black"), 3),),
    ),
    (
        "The Chinese ship leaves at nine o'clock.",
        (("same", ("Country of origin", "Chinese"), ("Departure time", "nine o'clock")),),
    ),
    (
        "The Indian ship with a blue chimney is to the left of the ship carrying coffee.",
        (
            ("same", ("Country of origin", "Indian"), ("Chimney colour", "blue")),
            ("left_of", ("Country of origin", "Indian"), ("Cargo", "coffee")),
        ),
    ),
    (
        "To the left of the ship carrying cocoa is a ship heading to Bangkok.",
        (("left_of", ("Destination", "Bangkok"), ("Cargo", "cocoa")),),
    ),
    (
        "The Thai ship is heading to Tokyo.",
        (("same", ("Country of origin", "Thai"), ("Destination", "Tokyo")),),
    ),
    (
        "The ship carrying rice has a green chimney.",
        (("same", ("Cargo", "rice"), ("Chimney colour", "green")),),
    ),
    (
        "The ship heading to Singapore leaves at five o'clock.",
        (("same", ("Destination", "Singapore"), ("Departure time", "five o'clock")),),
    ),
    (
        "The Malaysian ship leaves at seven o'clock and is to the right of the ship heading to Bangkok.",
        (
            ("same", ("Country of origin", "Malaysian"), ("Departure time", "seven o'clock")),
            ("left_of", ("Destination", "Bangkok"), ("Country of origin", "Malaysian")),
        ),
    ),
    (
        "The ship with a red chimney is heading to Seoul.",
        (("same", ("Chimney colour", "red"), ("Destination", "Seoul")),),
    ),
    (
        "Next to the ship leaving at seven o'clock is a ship with a white chimney.",
        (("adjacent", ("Departure time", "seven o'clock"), ("Chimney colour", "white")),),
    ),
    (
        "One of the two ships at the ends of the row carries corn.",
        (("at_end", ("Cargo", "corn")),),
    ),
    (
        "The ship with a black chimney leaves at eight o'clock.",
        (("same", ("Chimney colour", "black"), ("Departure time", "eight o'clock")),),
    ),
    (
        "The ship carrying corn is anchored next to the ship carrying rice.",
        (("adjacent", ("Cargo", "corn"), ("Cargo", "rice")),),
    ),
    (
        "The ship heading to Seoul leaves at six o'clock.",
        (("same", ("Destination", "Seoul"), ("Departure time", "six o'clock")),),
    ),
    (
        "The ship at the far left is heading to Bangkok.",
        (("same", ("Destination", "Bangkok"), 1),),
    ),
    (
        "The ship in the middle carries tea.",
        (("same", ("Cargo", "tea"), 3),),
    ),
)
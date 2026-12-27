def find_deck_name(decks: dict[str, int], deck_id: int) -> str | None:
    return next(
        (name for name, identifier in decks.items() if identifier == deck_id), None
    )

def clean_texts(texts: list[str]) -> list[str]:
    """Removes blank texts and the spaces around each text.

    Args:
        texts: The texts from the model.

    Returns:
        The clean texts in the same order.
    """
    return [text.strip() for text in texts if text.strip()]

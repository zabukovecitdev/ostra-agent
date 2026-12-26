from markdown_it import MarkdownIt

from ostra_agent.models import CodeBlock

MAX_BLOCKS_PER_PAGE = 12
MAX_BLOCK_LENGTH = 1000


def find_code_blocks(markdown: str) -> list[CodeBlock]:
    """Finds the code blocks and the commands in a page.

    Inline code is a command if it has a space, for example `uv sync --locked`. Code that is longer than
    `MAX_BLOCK_LENGTH` is not included, because code that is cut does not work.

    Args:
        markdown: The full Markdown of the page.

    Returns:
        A maximum of `MAX_BLOCKS_PER_PAGE` different blocks, in page order.
    """
    blocks: dict[str, CodeBlock] = {}
    for token in MarkdownIt().parse(markdown):
        for part in [token, *(token.children or [])]:
            text = part.content.strip("\n").rstrip()
            is_command = part.type == "code_inline" and " " in text.strip()
            if (is_command or part.type in ("fence", "code_block")) and 0 < len(text) <= MAX_BLOCK_LENGTH:
                language = next(iter(part.info.split()), "")
                blocks.setdefault(text, CodeBlock(language=language, text=text))

    return list(blocks.values())[:MAX_BLOCKS_PER_PAGE]


def format_code_blocks(blocks: list[CodeBlock], first_number: int = 1) -> str:
    """Writes the code blocks as numbered blocks for the prompt.

    Args:
        blocks: The code blocks.
        first_number: The number of the first block.

    Returns:
        The numbered blocks, or "(none)" if there are no blocks.
    """
    numbered = [f"code {number}:\n{block.text}" for number, block in enumerate(blocks, first_number)]

    return "\n\n".join(numbered) or "(none)"


def pick_code_blocks(numbers: list[int], blocks: list[CodeBlock]) -> list[CodeBlock]:
    """Gets the code blocks that the model selected.

    The model selects by number. Thus it cannot change or invent code.

    Args:
        numbers: The numbers from the model. The first block has the number 1.
        blocks: The code blocks that the model received.

    Returns:
        The selected blocks. Incorrect numbers and duplicate blocks are not included.
    """
    selected = [blocks[number - 1] for number in numbers if 1 <= number <= len(blocks)]

    return list({block.text: block for block in selected}.values())

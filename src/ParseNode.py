from dataclasses import dataclass, field
from src.Token import Token

@dataclass
class ParseNode:
  name: str
  token: Token | None = None
  children: list['ParseNode'] = field(default_factory=list)

  def print_tree(self, prefix="", is_last=True, is_root=True):
    label = self.name
    if self.token is not None:
      label += f": {self.token.text}"
    connector = "" if is_root else ("└── " if is_last else "├── ")
    print(prefix + connector + label)
    child_prefix = prefix
    if not is_root:
      child_prefix += "    " if is_last else "│   "
    for i, child in enumerate(self.children):
      child.print_tree(
        child_prefix,
        i == len(self.children) - 1,
        False
      )
import sys
from pathlib import Path

from src.LexicalAnalyzer import LexicalAnalyzer
from src.SymbolTable import SymbolTable
from src.Token import Token
from src.SyntaxAnalyzer import SyntaxAnalyzer
from src.SemanticAnalyzer import SemanticAnalyzer


def print_tokens(tokens: list[Token]):
  if len(tokens) == 0:
    print("No tokens found")
    return

  for token in tokens:
    line = token.attributes["line"]
    column = token.attributes["column"]
    print(
      f"{token.type:<15} {token.text!r:<20} "
      f"line={line}, column={column}"
    )


def print_symbol_table(symbol_table: SymbolTable):
  for name, entry in symbol_table.symbols.items():
    print(name, entry.occurrences)


def print_errors(errors):
  for error in errors:
    print(error)


if __name__ == "__main__":
  root = Path(__file__).resolve().parent
  source = sys.argv[1] if len(sys.argv) > 1 else str(root / "data/main.mjava")

  # lexical analysis
  lexer = LexicalAnalyzer(source)
  tokens = lexer.tokenize(str(root / "data/tokens.json"))

  print("TOKENS:")
  print_tokens(tokens)

  if not lexer.symbol_table.is_empty():
    print("\nSYMBOL TABLE:")
    print_symbol_table(lexer.symbol_table)

  if lexer.errors:
    print("\nLEXICAL ERRORS:")
    print_errors(lexer.errors)

  # syntax analysis
  parser = SyntaxAnalyzer(tokens)
  tree = parser.parse()

  if parser.errors:
    print("\nSYNTAX ERRORS:")
    print_errors(parser.errors)

  if not lexer.errors and not parser.errors:
    print("\nSyntax Analysis Successful.")
    print("\nPARSE TREE:")
    # tree.print_tree()

    analyzer = SemanticAnalyzer(tree)
    analyzer.analyze()
  else:
    print("\nSyntax Analysis Failed.")

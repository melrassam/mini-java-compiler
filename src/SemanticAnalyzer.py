from src.SemanticSymbolTable import SemanticSymbol, SemanticSymbolTables

class SemanticAnalyzer:
  def __init__(self, tree):
    self.tree = tree
    self.symbol_table = SemanticSymbolTables()
    self.errors = []
    self.class_scopes = {}

  def declare(self, node, kind, data_type, parameter_types=()):
    token = node.token
    symbol = SemanticSymbol(
      name=token.text,
      kind=kind,
      data_type=data_type,
      scope=self.symbol_table.current_scope.name,
      line=token.attributes["line"],
      column=token.attributes["column"],
      parameter_types=parameter_types
    )
    self.symbol_table.add(symbol)
    node.data_type = data_type
    node.symbol = symbol
    return symbol

  def register_classes(self):
    for node in self.tree.children:
      name_node = node.children[1]
      name = name_node.token.text
      if name in self.class_scopes:
        token = name_node.token
        self.errors.append(
          f"Line {token.attributes['line']}, "
          f"column {token.attributes['column']}: "
          f"Class '{name}' is already declared"
        )
        continue
      self.declare(name_node, "class", name)
      self.class_scopes[name] = self.symbol_table.enter_scope(
        name, "class"
      )
      self.symbol_table.exit_scope()


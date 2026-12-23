from dataclasses import dataclass, field

@dataclass
class SemanticSymbol:
  name: str
  kind: str
  data_type: str
  scope: str
  line: int
  column: int
  parameter_types: tuple[str, ...] = ()

@dataclass
class Scope:
  name: str
  kind: str
  parent: "Scope | None" = None
  symbols: list[SemanticSymbol] = field(default_factory=list)
  children: list["Scope"] = field(default_factory=list)

  def find(self, name, *kinds):
    return [
      s for s in self.symbols
      if s.name == name and (not kinds or s.kind in kinds)
    ]

class SemanticSymbolTable:
  def __init__(self):
    self.global_scope = Scope("global", "global")
    self.current_scope = self.global_scope
    self.scopes = [self.global_scope]

  def enter_scope(self, name, kind):
    scope = Scope(
      self.current_scope.name + "/" + name,
      kind,
      self.current_scope
    )
    self.scopes.append(scope)
    self.current_scope = scope
    return scope

  def exit_scope(self):
    if self.current_scope.parent is not None:
      self.current_scope = self.current_scope.parent

  def add(self, symbol):
    self.current_scope.symbols.append(symbol)

  def lookup(self, name, *kinds):
    scope = self.current_scope
    while scope is not None:
      matches = scope.find(name, *kinds)
      if matches:
        return matches[0]
      scope = scope.parent
    return None

  def enter_existing_scope(self, scope):
      self.current_scope = scope

  def lookup_all(self, name, *kinds):
    scope = self.current_scope

    while scope is not None:
      matches = scope.find(name, *kinds)
      if matches:
          return matches
      scope = scope.parent
    return []
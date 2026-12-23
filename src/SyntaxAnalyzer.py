from src.Token import Token
from src.ParseNode import ParseNode

class SyntaxAnalyzer:
  TYPE_TOKENS = ("INT", "FLOAT", "BOOLEAN_TYPE", "CHAR", "STRING_TYPE")

  def __init__(self, tokens: list[Token]):
    line, column = 1, 1
    if tokens:
      last = tokens[-1]
      line = last.attributes["line"]
      column = last.attributes["column"] + len(last.text)
    self.tokens = tokens + [
      Token("", "EOF", {"line": line, "column": column})
    ]
    self.pos = 0
    self.errors = []

  def current(self):
    return self.tokens[self.pos]

  def peek(self):
    return self.tokens[min(self.pos + 1, len(self.tokens) - 1)]

  def check(self, *types):
    return self.current().type in types

  def advance(self):
    token = self.current()
    if token.type != "EOF":
      self.pos += 1
    return token

  def expect(self, *types):
    token = self.current()
    if token.type not in types:
      line = token.attributes["line"]
      column = token.attributes["column"]
      expected = " or ".join(types)
      found = repr(token.text) if token.type != "EOF" else "end of file"
      raise SyntaxError(
        f"Line {line}, column {column}: "
        f"Expected {expected}, found {found} ({token.type})"
      )
    self.advance()
    return ParseNode(token.type, token=token)

  def synchronize(self, start, *stop_types):
    if self.pos == start and not self.check("EOF"):
      self.advance()
    while not self.check("EOF", *stop_types):
      self.advance()
    if "SEMICOLON" in stop_types and self.check("SEMICOLON"):
      self.advance()

  def parse(self):
    self.pos = 0
    self.errors = []
    return self.parse_program()

  def parse_program(self):
    node = ParseNode("Program")
    if self.check("EOF"):
      try:
        self.expect("CLASS")
      except SyntaxError as error:
        self.errors.append(str(error))
      return node
    while not self.check("EOF"):
      start = self.pos
      try:
        node.children.append(self.parse_class())
      except SyntaxError as error:
        self.errors.append(str(error))
        self.synchronize(start, "CLASS")
    return node

  def parse_class(self):
    node = ParseNode("ClassDecl")
    node.children.append(self.expect("CLASS"))
    node.children.append(self.expect("ID"))
    node.children.append(self.expect("LCUR"))
    while not self.check("RCUR", "EOF", "CLASS"):
      start = self.pos
      try:
        node.children.append(self.parse_member())
      except SyntaxError as error:
        self.errors.append(str(error))
        self.synchronize(
          start, "SEMICOLON", "RCUR", "CLASS",
          "PUBLIC", "STATIC", "VOID", *self.TYPE_TOKENS
        )
    node.children.append(self.expect("RCUR"))
    return node

  def parse_member(self):
    modifiers = self.parse_modifiers()
    if self.check("VOID"):
      return_type = ParseNode(
        "ReturnType", children=[self.expect("VOID")]
      )
      name = self.expect("ID")
      method = self.parse_method(return_type, name, modifiers)
      return ParseNode("Member", children=[method])
    data_type = self.parse_type()
    name = self.expect("ID")
    if self.check("LPAR"):
      return_type = ParseNode("ReturnType", children=[data_type])
      member = self.parse_method(return_type, name, modifiers)
    else:
      member = self.parse_field(data_type, name, modifiers)
    return ParseNode("Member", children=[member])

  def parse_field(self, data_type, name, modifiers):
    declaration = self.parse_var_decl(data_type, name)
    return ParseNode("FieldDecl", children=[
      modifiers,
      declaration,
      self.expect("SEMICOLON")
    ])

  def parse_method(self, return_type, name, modifiers):
    node = ParseNode("MethodDecl", children=[
      modifiers, return_type, name
    ])
    node.children.append(self.expect("LPAR"))
    node.children.append(self.parse_param_list())
    node.children.append(self.expect("RPAR"))
    node.children.append(self.parse_block())
    return node

  def parse_modifiers(self):
    node = ParseNode("Modifiers")
    if self.check("PUBLIC"):
      node.children.append(self.expect("PUBLIC"))
    if self.check("STATIC"):
      node.children.append(self.expect("STATIC"))
    return node

  def parse_type(self):
    node = ParseNode("Type")
    node.children.append(self.parse_base_type())
    if self.check("LSQU"):
      node.children.append(self.expect("LSQU"))
      node.children.append(self.expect("RSQU"))
    return node

  def parse_base_type(self):
    return ParseNode("BaseType", children=[
      self.expect(*self.TYPE_TOKENS)
    ])

  def parse_param_list(self):
    node = ParseNode("ParamList")
    if self.check("RPAR"):
      return node
    node.children.append(self.parse_type())
    node.children.append(self.expect("ID"))
    while self.check("COMMA"):
      node.children.append(self.expect("COMMA"))
      node.children.append(self.parse_type())
      node.children.append(self.expect("ID"))
    return node

  def parse_block(self):
    node = ParseNode("Block")
    node.children.append(self.expect("LCUR"))
    while not self.check("RCUR", "EOF", "CLASS"):
      start = self.pos
      try:
        node.children.append(self.parse_statement())
      except SyntaxError as error:
        self.errors.append(str(error))
        self.synchronize(
          start, "SEMICOLON", "RCUR", "CLASS", "LCUR",
          "IF", "WHILE", "FOR", "RETURN", "ID",
          *self.TYPE_TOKENS
        )
    node.children.append(self.expect("RCUR"))
    return node

  def parse_statement(self):
    node = ParseNode("Statement")
    if self.check("IF"):
      node.children.append(self.parse_if())
    elif self.check("WHILE"):
      node.children.append(self.parse_while())
    elif self.check("FOR"):
      node.children.append(self.parse_for())
    elif self.check("LCUR"):
      node.children.append(self.parse_block())
    else:
      if self.check(*self.TYPE_TOKENS):
        node.children.append(self.parse_var_decl())
      elif self.check("RETURN"):
        node.children.append(self.parse_return())
      else:
        node.children.append(self.parse_assignment_or_expression())
      node.children.append(self.expect("SEMICOLON"))
    return node

  def parse_var_decl(self, data_type=None, name=None):
    node = ParseNode("VarDecl")
    if data_type is None:
      data_type = self.parse_type()
    if name is None:
      name = self.expect("ID")
    node.children.extend([data_type, name])
    if self.check("ASSIGN"):
      node.children.append(self.expect("ASSIGN"))
      node.children.append(self.parse_expression())
    return node

  def parse_assign_stmt(self, variable=None):
    if variable is None:
      variable = self.parse_variable()
    return ParseNode("AssignStmt", children=[
      variable,
      self.expect("ASSIGN"),
      self.parse_expression()
    ])

  def parse_expr_stmt(self):
    return ParseNode("ExprStmt", children=[self.parse_expression()])

  def parse_assignment_or_expression(self):
    # Both an assignment and an expression can start with an identifier.
    # Try reading the variable; if no ASSIGN follows, restart as an expression.
    if self.check("ID"):
      start = self.pos
      variable = self.parse_variable()
      if self.check("ASSIGN"):
        return self.parse_assign_stmt(variable)
      self.pos = start
    return self.parse_expr_stmt()

  def parse_return(self):
    node = ParseNode("ReturnStmt")
    node.children.append(self.expect("RETURN"))
    if not self.check("SEMICOLON"):
      node.children.append(self.parse_expression())
    return node

  def parse_if(self):
    node = ParseNode("IfStmt", children=[
      self.expect("IF"),
      self.expect("LPAR"),
      self.parse_expression(),
      self.expect("RPAR"),
      self.parse_statement()
    ])
    # ELSE is consumed by the nearest unmatched IF.
    if self.check("ELSE"):
      node.children.append(self.expect("ELSE"))
      node.children.append(self.parse_statement())
    return node

  def parse_while(self):
    return ParseNode("WhileStmt", children=[
      self.expect("WHILE"),
      self.expect("LPAR"),
      self.parse_expression(),
      self.expect("RPAR"),
      self.parse_statement()
    ])

  def parse_for(self):
    return ParseNode("ForStmt", children=[
      self.expect("FOR"),
      self.expect("LPAR"),
      self.parse_for_init(),
      self.expect("SEMICOLON"),
      self.parse_expression(),
      self.expect("SEMICOLON"),
      self.parse_for_update(),
      self.expect("RPAR"),
      self.parse_statement()
    ])

  def parse_for_init(self):
    node = ParseNode("ForInit")
    if self.check(*self.TYPE_TOKENS):
      node.children.append(self.parse_var_decl())
    else:
      node.children.append(self.parse_assign_stmt())
    return node

  def parse_for_update(self):
    return ParseNode("ForUpdate", children=[
      self.parse_assignment_or_expression()
    ])

  def parse_variable(self):
    node = ParseNode("Variable")
    node.children.append(self.expect("ID"))
    if self.check("LSQU"):
      node.children.append(self.expect("LSQU"))
      node.children.append(self.parse_expression())
      node.children.append(self.expect("RSQU"))
    return node

  # Expressions: one method for each precedence level.

  def parse_expression(self):
    return ParseNode("Expression", children=[self.parse_logical_or()])
  def parse_logical_or(self):
    node = ParseNode("LogicalOr", children=[self.parse_logical_and()])
    while self.check("OROP"):
      node.children.append(self.expect("OROP"))
      node.children.append(self.parse_logical_and())
    return node

  def parse_logical_and(self):
    node = ParseNode("LogicalAnd", children=[self.parse_bit_or()])
    while self.check("ANDOP"):
      node.children.append(self.expect("ANDOP"))
      node.children.append(self.parse_bit_or())
    return node

  def parse_bit_or(self):
    node = ParseNode("BitOr", children=[self.parse_bit_xor()])
    while self.check("BITOROP"):
      node.children.append(self.expect("BITOROP"))
      node.children.append(self.parse_bit_xor())
    return node

  def parse_bit_xor(self):
    node = ParseNode("BitXor", children=[self.parse_bit_and()])
    while self.check("BITXOROP"):
      node.children.append(self.expect("BITXOROP"))
      node.children.append(self.parse_bit_and())
    return node

  def parse_bit_and(self):
    node = ParseNode("BitAnd", children=[self.parse_equality()])
    while self.check("BITANDOP"):
      node.children.append(self.expect("BITANDOP"))
      node.children.append(self.parse_equality())
    return node

  def parse_equality(self):
    node = ParseNode("Equality", children=[self.parse_comparison()])
    while self.check("LOGOP") and self.current().text in ("==", "!="):
      node.children.append(self.expect("LOGOP"))
      node.children.append(self.parse_comparison())
    return node

  def parse_comparison(self):
    node = ParseNode("Comparison", children=[self.parse_additive()])
    while self.check("LOGOP") and self.current().text in ("<", ">", "<=", ">="):
      node.children.append(self.expect("LOGOP"))
      node.children.append(self.parse_additive())
    return node

  def parse_additive(self):
    node = ParseNode("Additive", children=[self.parse_term()])
    while self.check("ADDOP"):
      node.children.append(self.expect("ADDOP"))
      node.children.append(self.parse_term())
    return node

  def parse_term(self):
    node = ParseNode("Term", children=[self.parse_unary()])
    while self.check("MULOP"):
      node.children.append(self.expect("MULOP"))
      node.children.append(self.parse_unary())
    return node

  def parse_unary(self):
    node = ParseNode("Unary")
    if self.check("NOTOP", "BITNOTOP", "ADDOP"):
      node.children.append(self.expect("NOTOP", "BITNOTOP", "ADDOP"))
      node.children.append(self.parse_unary())
    else:
      node.children.append(self.parse_primary())
    return node

  def parse_primary(self):
    node = ParseNode("Primary")
    if self.check("LPAR"):
      node.children.append(self.expect("LPAR"))
      node.children.append(self.parse_expression())
      node.children.append(self.expect("RPAR"))
    elif self.check("ID"):
      if self.peek().type in ("DOT", "LPAR"):
        node.children.append(self.parse_method_call())
      else:
        node.children.append(self.parse_variable())
    else:
      node.children.append(
        self.expect("NUMBER", "STRING", "BOOLEAN", "ID", "LPAR")
      )
    return node

  def parse_method_call(self):
    node = ParseNode("MethodCall")
    node.children.append(self.expect("ID"))
    while self.check("DOT"):
      node.children.append(self.expect("DOT"))
      node.children.append(self.expect("ID"))
    node.children.append(self.expect("LPAR"))
    node.children.append(self.parse_arg_list())
    node.children.append(self.expect("RPAR"))
    return node

  def parse_arg_list(self):
    node = ParseNode("ArgList")
    if self.check("RPAR"):
      return node
    node.children.append(self.parse_expression())
    while self.check("COMMA"):
      node.children.append(self.expect("COMMA"))
      node.children.append(self.parse_expression())
    return node

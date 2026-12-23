from src.SemanticSymbolTable import SemanticSymbol, SemanticSymbolTable

class SemanticAnalyzer:
  ERROR = "ERROR"

  TYPE_MAP = {
    "INT": "int",
    "FLOAT": "float",
    "BOOLEAN_TYPE": "boolean",
    "CHAR": "char",
    "STRING_TYPE": "String"
  }

  NUMERIC_TYPES = {"int", "float"}

  VARIABLE_KINDS = {
    "field", "parameter", "variable"
  }

  def __init__(self, tree):
    self.tree = tree

    self.symbol_table = SemanticSymbolTable()
    self.errors = []

    self.class_scopes = {}
    self.current_class = None
    self.current_method = None

    self.scope_counter = 0
    self.has_main = False
    self.method_locals = {}
    self.initializing_field = None

  # --------------------------------------------------
  # General Helpers
  # --------------------------------------------------
  def first_token(self, node):
    if node is None:
      return None
    if node.token is not None:
      return node.token
    for child in node.children:
      token = self.first_token(child)
      if token is not None:
        return token
    return None

  def report_error(self, node, message):
    token = self.first_token(node)
    if token is None:
      line, column = 1, 1
    else:
      line = token.attributes.get("line", 1)
      column = token.attributes.get("column", 1)

    self.errors.append(
      f"Semantic Error at line {line}, "
      f"column {column}: {message}"
    )

  def get_type(self, node):
    # Convert Type / ReturnType ParseNode
    # into a semantic type string.

    if node is None:
      return self.ERROR

    if node.name == "ReturnType":
      if node.children[0].name == "VOID":
        return "void"
      return self.get_type(node.children[0])

    if node.name == "BaseType":
      return self.get_base_type(node)

    if node.name != "Type":
      return self.ERROR

    base_type = None
    for child in node.children:
      if child.name == "BaseType":
        base_type = self.get_type(child)

    if base_type is None:
      return self.ERROR

    is_array = any(
      child.name == "LSQU"
      for child in node.children
    )

    return base_type + "[]" if is_array else base_type

  def get_base_type(self, node):
    if node.name == "BaseType":
      token = self.first_token(node)
      if token != None: # to disable warning :-)
        return self.TYPE_MAP.get(token.type, self.ERROR)

    return self.ERROR

  def is_numeric(self, data_type):
    return data_type in self.NUMERIC_TYPES

  def is_compatible(self, target, source):
    # Can a value of source type be assigned
    # to a variable of target type?

    if self.ERROR in (target, source):
      return True

    if target == source:
      return True

    return target == "float" and source == "int"

  def is_local_kind(self, kind):
    return kind in ("variable", "parameter")

  # --------------------------------------------------
  # Declaration Management
  # --------------------------------------------------
  def declare(
    self,
    node,
    kind,
    data_type,
    parameter_types=()
  ):
    token = node.token

    if token is None:
      return None

    name = token.text
    scope = self.symbol_table.current_scope

    # Local variables and parameters may shadow fields, but not another
    # local variable or parameter in the same method.
    if self.is_local_kind(kind) and name in self.method_locals:
      old = self.method_locals[name]
      self.report_error(
        node,
        f"'{name}' is already declared in this method "
        f"(first declared at line {old.line})."
      )
      node.data_type = self.ERROR
      return None

    existing = scope.find(name)

    for old in existing:
      # Variables and parameters share a namespace.
      if (
        self.is_local_kind(kind)
        and self.is_local_kind(old.kind)
      ):
        self.report_error(
          node,
          f"'{name}' is already declared in "
          f"this scope (first declared at line "
          f"{old.line})."
        )
        return None

      # Same-kind fields/classes cannot be redeclared.
      if kind == old.kind and kind != "method":
        self.report_error(
          node,
          f"{kind.capitalize()} '{name}' "
          f"is already declared in this scope "
          f"(first declared at line {old.line})."
        )
        return None

      # Methods may be overloaded, but not with
      # identical parameter signatures.
      if kind == "method" and old.kind == "method":
        if old.parameter_types == tuple(parameter_types):
          self.report_error(
            node,
            f"Method '{name}' with this parameter "
            f"signature is already declared "
            f"(first declared at line {old.line})."
          )
          return None

    symbol = SemanticSymbol(
      name=name,
      kind=kind,
      data_type=data_type,
      scope=scope.name,
      line=token.attributes.get("line", 1),
      column=token.attributes.get("column", 1),
      parameter_types=tuple(parameter_types)
    )

    self.symbol_table.add(symbol)

    if self.is_local_kind(kind):
      self.method_locals[name] = symbol

    node.data_type = data_type
    node.symbol = symbol

    return symbol

  # --------------------------------------------------
  # Pass 1: Register All Declarations
  # --------------------------------------------------
  def register_classes(self):
    for class_node in self.tree.children:
      if class_node.name != "ClassDecl":
        continue

      name_node = class_node.children[1]
      name = name_node.token.text

      if name in self.class_scopes:
        self.report_error(
          name_node,
          f"Class '{name}' is already declared."
        )
        continue

      symbol = self.declare(
        name_node,
        "class",
        name
      )

      if symbol is None:
        continue

      scope = self.symbol_table.enter_scope(
        name,
        "class"
      )

      self.class_scopes[name] = scope
      self.symbol_table.exit_scope()

  def get_method_parameters(self, param_list):
    # ParamList structure:
    # Type ID COMMA Type ID ...

    parameters = []

    children = param_list.children
    i = 0

    while i < len(children):
      if children[i].name == "Type":
        data_type = self.get_type(children[i])
        name_node = children[i + 1]

        parameters.append(
          (name_node, data_type)
        )
        i += 2

      else:
        i += 1

    return parameters

  def register_class_members(self, class_node):
    class_name = class_node.children[1].token.text

    if class_node.children[1].symbol is None:
      return

    self.symbol_table.enter_existing_scope(
      self.class_scopes[class_name]
    )

    for member_node in class_node.children[3:-1]:

      declaration = member_node.children[0]

      if declaration.name == "FieldDecl":
        self.register_field(declaration)

      elif declaration.name == "MethodDecl":
        self.register_method(declaration)

    self.symbol_table.exit_scope()

  def register_field(self, node):
    # FieldDecl:
    # Modifiers, VarDecl, SEMICOLON

    var_decl = node.children[1]

    type_node = var_decl.children[0]
    name_node = var_decl.children[1]

    data_type = self.get_type(type_node)

    self.declare(
      name_node,
      "field",
      data_type
    )

  def register_method(self, node):
    # MethodDecl:
    # Modifiers, ReturnType, ID, LPAR,
    # ParamList, RPAR, Block

    return_type = self.get_type(node.children[1])
    name_node = node.children[2]
    param_list = node.children[4]

    parameters = self.get_method_parameters(param_list)

    parameter_types = tuple(
      data_type
      for _, data_type in parameters
    )

    symbol = self.declare(
      name_node,
      "method",
      return_type,
      parameter_types
    )

    if symbol is None:
      return

    if (
      name_node.token.text == "main"
      and return_type == "void"
      and self.has_modifier(node, "PUBLIC")
      and self.has_modifier(node, "STATIC")
    ):
      self.has_main = True

  def has_modifier(self, method_node, modifier):

    modifiers = method_node.children[0]

    return any(
      child.name == modifier
      for child in modifiers.children
    )

  def collect_declarations(self):
    self.register_classes()

    for class_node in self.tree.children:
      if class_node.name == "ClassDecl":
        self.register_class_members(class_node)

  # --------------------------------------------------
  # Pass 2: Analyze Classes and Methods
  # --------------------------------------------------
  def analyze_program(self):
    self.collect_declarations()

    for class_node in self.tree.children:

      if class_node.name == "ClassDecl":
        self.analyze_class(class_node)

    if not self.has_main:
      self.report_error(
        self.tree,
        "Program must contain a "
        "public static void main method."
      )

  def analyze_class(self, node):
    class_name = node.children[1].token.text

    if node.children[1].symbol is None:
      return

    self.current_class = class_name

    self.symbol_table.enter_existing_scope(
      self.class_scopes[class_name]
    )

    for member_node in node.children[3:-1]:
      declaration = member_node.children[0]

      if declaration.name == "FieldDecl":
        self.analyze_field(declaration)

      elif declaration.name == "MethodDecl":
        self.analyze_method(declaration)

    self.symbol_table.exit_scope()

    self.current_class = None

  # --------------------------------------------------
  # Fields
  # --------------------------------------------------
  def analyze_field(self, node):
    var_decl = node.children[1]

    if len(var_decl.children) == 4:
      declared_type = self.get_type(
        var_decl.children[0]
      )

      expression = var_decl.children[3]

      # Fields are registered before method bodies. In a field
      # initializer, reject references to fields declared later.
      self.initializing_field = var_decl.children[1].symbol
      actual_type = self.analyze_expression(expression)
      self.initializing_field = None

      if not self.is_compatible(declared_type, actual_type):
        self.report_error(
          expression,
          f"Cannot initialize field of type "
          f"'{declared_type}' with "
          f"'{actual_type}'."
        )

  # --------------------------------------------------
  # Methods and Parameters
  # --------------------------------------------------
  def analyze_method(self, node):
    name_node = node.children[2]
    method_symbol = name_node.symbol

    if method_symbol is None:
      return

    self.current_method = method_symbol
    self.method_locals = {}

    self.symbol_table.enter_scope(
      f"{method_symbol.name}@{method_symbol.line}:{method_symbol.column}",
      "method"
    )

    parameters = self.get_method_parameters(
      node.children[4]
    )

    for parameter_node, data_type in parameters:
      self.declare(
        parameter_node,
        "parameter",
        data_type
      )

    body = node.children[6]

    # The method scope contains parameters; its body has a block scope.
    self.analyze_block(body)

    if (
      method_symbol.data_type != "void"
      and not self.guarantees_return(body)
    ):
      self.report_error(
        body,
        f"Method '{method_symbol.name}' "
        f"must return a value of type "
        f"'{method_symbol.data_type}' "
        f"on all paths."
      )

    self.symbol_table.exit_scope()
    self.current_method = None
    self.method_locals = {}

  # --------------------------------------------------
  # Blocks and Statements
  # --------------------------------------------------
  def analyze_block(self, node, create_scope=True):
    if create_scope:
      self.scope_counter += 1

      self.symbol_table.enter_scope(
        f"block{self.scope_counter}",
        "block"
      )

    for child in node.children:
      if child.name in ("LCUR", "RCUR"):
        continue

      self.analyze_statement(child)

    if create_scope:
      self.symbol_table.exit_scope()

  def analyze_statement(self, node):
    if node.name in ("Statement", "ForInit", "ForUpdate"):
      for child in node.children:
        if child.name == "SEMICOLON":
          continue

        self.analyze_statement(child)
      return

    if node.name == "Block":
      self.analyze_block(node)
      return

    if node.name == "VarDecl":
      self.analyze_var_decl(node)
      return

    if node.name == "AssignStmt":
      self.analyze_assignment(node)
      return

    if node.name == "ExprStmt":
      self.analyze_expression(node.children[0])
      return

    if node.name == "IfStmt":
      self.analyze_if(node)
      return

    if node.name == "WhileStmt":
      self.analyze_while(node)
      return

    if node.name == "ForStmt":
      self.analyze_for(node)
      return

    if node.name == "ReturnStmt":
      self.analyze_return(node)
      return

  # --------------------------------------------------
  # Variable Declarations
  # --------------------------------------------------
  def analyze_var_decl(self, node):
    type_node = node.children[0]
    name_node = node.children[1]

    declared_type = self.get_type(type_node)

    symbol = self.declare(
      name_node,
      "variable",
      declared_type
    )

    # No initializer.
    if len(node.children) == 2:
      return

    expression = node.children[3]

    actual_type = self.analyze_expression(
      expression
    )

    if symbol is not None and not self.is_compatible(
      declared_type,
      actual_type
    ):
      self.report_error(
        expression,
        f"Variable '{symbol.name}' is declared "
        f"as '{declared_type}', but its initializer "
        f"has type '{actual_type}'."
      )

  # --------------------------------------------------
  # Assignments
  # --------------------------------------------------
  def analyze_assignment(self, node):
    variable_node = node.children[0]
    expression = node.children[2]

    target_type = self.analyze_variable(variable_node)

    source_type = self.analyze_expression(expression)

    if not self.is_compatible(target_type, source_type):
      self.report_error(
        expression,
        f"Cannot assign '{source_type}' "
        f"to variable of type '{target_type}'."
      )

  # --------------------------------------------------
  # Conditions
  # --------------------------------------------------
  def check_condition(self, expression, statement_name):
    condition_type = self.analyze_expression(
      expression
    )

    if condition_type not in ("boolean", self.ERROR):
      self.report_error(
        expression,
        f"{statement_name} condition must be "
        f"'boolean', found '{condition_type}'."
      )

  def analyze_if(self, node):
    self.check_condition(
      node.children[2],
      "If"
    )

    self.analyze_statement(node.children[4])

    if len(node.children) > 5:
      self.analyze_statement(node.children[6])

  def analyze_while(self, node):
    self.check_condition(
      node.children[2],
      "While"
    )

    self.analyze_statement(node.children[4])

  def analyze_for(self, node):
    self.scope_counter += 1

    self.symbol_table.enter_scope(
      f"for{self.scope_counter}",
      "block"
    )

    # for(init; condition; update)
    self.analyze_statement(node.children[2])

    self.check_condition(
      node.children[4],
      "For"
    )

    self.analyze_statement(node.children[6])

    self.analyze_statement(node.children[8])

    self.symbol_table.exit_scope()

  # --------------------------------------------------
  # Return Statements
  # --------------------------------------------------
  def analyze_return(self, node):
    if self.current_method is None:
      self.report_error(
        node,
        "Return statement outside a method."
      )
      return

    expected = self.current_method.data_type

    has_expression = len(node.children) > 1

    if expected == "void":
      if has_expression:
        self.analyze_expression(node.children[1])
        self.report_error(
          node,
          "Void method cannot return a value."
        )
      return

    if not has_expression:
      self.report_error(
        node,
        f"Method must return a value of type "
        f"'{expected}'."
      )
      return

    actual = self.analyze_expression(
      node.children[1]
    )

    if not self.is_compatible(expected, actual):
      self.report_error(
        node.children[1],
        f"Expected return type '{expected}', "
        f"found '{actual}'."
      )

  def guarantees_return(self, node):
    # Conservative return-path analysis.
    # Loops are not considered guaranteed returns.

    if node.name == "ReturnStmt":
      return True

    if node.name == "Statement":
      return any(
        self.guarantees_return(child)
        for child in node.children
        if child.name != "SEMICOLON"
      )

    if node.name == "Block":
      for child in node.children:
        if self.guarantees_return(child):
          return True
      return False

    if node.name == "IfStmt":
      if len(node.children) <= 5:
        return False

      return (
        self.guarantees_return(node.children[4])
        and self.guarantees_return(node.children[6])
      )
    return False

  # --------------------------------------------------
  # Variables and Array Access
  # --------------------------------------------------
  def analyze_variable(self, node):
    name_node = node.children[0]
    name = name_node.token.text

    symbol = self.symbol_table.lookup(
      name,
      "variable",
      "parameter",
      "field"
    )

    # Analyze the index even when the base identifier is invalid.
    index_type = None
    if len(node.children) > 1:
      index_type = self.analyze_expression(node.children[2])

    if symbol is None:
      self.report_error(
        name_node,
        f"Undeclared variable '{name}'."
      )
      name_node.data_type = self.ERROR
      node.data_type = self.ERROR
      return self.ERROR

    name_node.symbol = symbol
    name_node.data_type = symbol.data_type
    node.symbol = symbol
    data_type = symbol.data_type

    if (
      self.initializing_field is not None
      and symbol.kind == "field"
      and symbol.scope == self.initializing_field.scope
      and (symbol.line, symbol.column) >
          (self.initializing_field.line, self.initializing_field.column)
    ):
      self.report_error(name_node, f"Field '{name}' is used before its declaration.")
      node.data_type = self.ERROR
      return self.ERROR

    if index_type is not None:
      if not data_type.endswith("[]"):
        self.report_error(name_node, f"Variable '{name}' is not an array.")
        node.data_type = self.ERROR
        return self.ERROR

      if index_type == self.ERROR:
        node.data_type = self.ERROR
        return self.ERROR

      if index_type != "int":
        self.report_error(
          node.children[2],
          f"Array index must be 'int', found '{index_type}'."
        )
        node.data_type = self.ERROR
        return self.ERROR

      data_type = data_type[:-2]

    node.data_type = data_type
    return data_type

  # --------------------------------------------------
  # Method Calls
  # --------------------------------------------------
  def analyze_method_call(self, node):
    # MethodCall: ID (DOT ID)* LPAR ArgList RPAR
    name_nodes = [child for child in node.children if child.name == "ID"]
    method_name_node = name_nodes[-1]
    method_name = method_name_node.token.text

    arg_list = next(child for child in node.children if child.name == "ArgList")
    arguments = [
      self.analyze_expression(child)
      for child in arg_list.children
      if child.name == "Expression"
    ]

    node.data_type = self.ERROR
    method_name_node.data_type = self.ERROR

    # The grammar has no object or package types. A qualified call can
    # name a declared class, e.g. Student.add(1, 2).
    if len(name_nodes) == 1:
      methods = self.symbol_table.lookup_all(method_name, "method")
    elif len(name_nodes) == 2:
      class_node = name_nodes[0]
      class_name = class_node.token.text
      class_scope = self.class_scopes.get(class_name)

      if class_scope is None:
        self.report_error(class_node, f"Undeclared class '{class_name}'.")
        class_node.data_type = self.ERROR
        return self.ERROR

      class_symbol = self.symbol_table.global_scope.find(class_name, "class")[0]
      class_node.symbol = class_symbol
      class_node.data_type = class_symbol.data_type
      methods = class_scope.find(method_name, "method")
    else:
      self.report_error(node, "A qualified method call must use ClassName.method.")
      return self.ERROR

    if not methods:
      self.report_error(method_name_node, f"Undeclared method '{method_name}'.")
      return self.ERROR

    # Avoid extra type mismatch errors if an argument is already invalid.
    if self.ERROR in arguments:
      return self.ERROR

    compatible_methods = []

    for method in methods:
      if len(method.parameter_types) != len(arguments):
        continue

      if all(
        self.is_compatible(expected, actual)
        for expected, actual in zip(method.parameter_types, arguments)
      ):
        # Prefer the exact signature; otherwise use the fewest widenings.
        widenings = sum(
          expected != actual
          for expected, actual in zip(method.parameter_types, arguments)
        )
        compatible_methods.append((widenings, method))

    if not compatible_methods:
      expected_signatures = [str(method.parameter_types) for method in methods]
      self.report_error(
        method_name_node,
        f"No matching overload for method '{method_name}'. "
        f"Found argument types {tuple(arguments)}; "
        f"available signatures: {', '.join(expected_signatures)}."
      )
      return self.ERROR

    best_score = min(score for score, _ in compatible_methods)
    best_methods = [
      method for score, method in compatible_methods if score == best_score
    ]

    if len(best_methods) != 1:
      self.report_error(method_name_node, f"Ambiguous call to method '{method_name}'.")
      return self.ERROR

    method = best_methods[0]
    method_name_node.symbol = method
    method_name_node.data_type = method.data_type
    node.symbol = method
    node.data_type = method.data_type
    return method.data_type

  # --------------------------------------------------
  # Expression Analysis
  # --------------------------------------------------
  def analyze_expression(self, node):
    if node is None:
      return self.ERROR

    if node.name == "Expression":
      node.data_type = self.analyze_expression(node.children[0])
      return node.data_type

    if node.name in (
      "LogicalOr",
      "LogicalAnd",
      "BitOr",
      "BitXor",
      "BitAnd",
      "Equality",
      "Comparison",
      "Additive",
      "Term"
    ):
      return self.analyze_binary_chain(node)

    if node.name == "Unary":
      return self.analyze_unary(node)

    if node.name == "Primary":
      return self.analyze_primary(node)

    if node.name == "Variable":
      return self.analyze_variable(node)

    if node.name == "MethodCall":
      return self.analyze_method_call(node)

    if node.name in ("NUMBER", "STRING", "BOOLEAN"):
      return self.analyze_literal(node)

    node.data_type = self.ERROR
    return self.ERROR

  def analyze_literal(self, node):
    token = node.token

    if token.type == "NUMBER":
      data_type = (
        "float" if "." in token.text else "int"
      )

    elif token.type == "BOOLEAN":
      data_type = "boolean"

    elif token.type == "STRING":
      text = token.text

      if text.startswith("'") and text.endswith("'"):
        content = text[1:-1]
        if len(content) == 1 or (
          len(content) == 2
          and content[0] == "\\"
        ):
          data_type = "char"
        else:
          self.report_error(
            node,
            "Character literal must contain "
            "exactly one character."
          )
          data_type = self.ERROR
      else:
        data_type = "String"

    else:
      data_type = self.ERROR

    node.data_type = data_type
    return data_type

  def analyze_primary(self, node):
    if not node.children:
      return self.ERROR

    child = node.children[0]

    if child.name == "LPAR":
      expression = node.children[1]
      data_type = self.analyze_expression(expression)

    else:
      data_type = self.analyze_expression(child)

    node.data_type = data_type
    return data_type

  # --------------------------------------------------
  # Unary Operators
  # --------------------------------------------------
  def analyze_unary(self, node):
    node.data_type = self.ERROR

    if len(node.children) == 1:
      data_type = self.analyze_expression(
        node.children[0]
      )

      node.data_type = data_type
      return data_type

    operator = node.children[0].token.text

    operand_type = self.analyze_expression(
      node.children[1]
    )

    if operand_type == self.ERROR:
      return self.ERROR

    if operator == "!":
      if operand_type != "boolean":
        self.report_error(
          node,
          "Logical NOT requires a boolean operand."
        )
        return self.ERROR

      result = "boolean"

    elif operator in ("+", "-"):
      if not self.is_numeric(operand_type):
        self.report_error(
          node,
          f"Unary '{operator}' requires "
          f"a numeric operand."
        )
        return self.ERROR

      result = operand_type

    elif operator == "~":
      if operand_type != "int":
        self.report_error(
          node,
          "Bitwise NOT requires an int operand."
        )
        return self.ERROR

      result = "int"

    else:
      result = self.ERROR

    node.data_type = result
    return result

  # --------------------------------------------------
  # Binary Expressions
  # --------------------------------------------------
  def analyze_binary_chain(self, node):
    children = node.children

    if not children:
      return self.ERROR

    result_type = self.analyze_expression(
      children[0]
    )

    i = 1

    while i + 1 < len(children):
      operator_node = children[i]
      right_node = children[i + 1]

      operator = operator_node.token.text

      right_type = self.analyze_expression(
        right_node
      )

      result_type = self.apply_binary_operator(
        operator_node,
        operator,
        result_type,
        right_type
      )

      i += 2

    node.data_type = result_type
    return result_type

  def apply_binary_operator(
    self,
    node,
    operator,
    left,
    right
  ):
    if self.ERROR in (left, right):
      return self.ERROR

    # Arithmetic operators.
    if operator in ("+", "-", "*", "/", "%"):
      if not (
        self.is_numeric(left)
        and self.is_numeric(right)
      ):
        self.report_error(
          node,
          f"Operator '{operator}' requires "
          f"numeric operands, found "
          f"'{left}' and '{right}'."
        )
        return self.ERROR

      return (
        "float"
        if "float" in (left, right)
        else "int"
      )

    # Logical operators.
    if operator in ("&&", "||"):
      if left != "boolean" or right != "boolean":
        self.report_error(
          node,
          f"Operator '{operator}' requires "
          f"boolean operands."
        )
        return self.ERROR

      return "boolean"

    # Mini Java requires compatible operands for all LOGOP comparisons.
    if operator in ("==", "!=", "<", ">", "<=", ">="):
      if "void" in (left, right) or not (
        self.is_compatible(left, right) or self.is_compatible(right, left)
      ):
        self.report_error(
          node,
          f"Cannot compare '{left}' and '{right}' using '{operator}'."
        )
        return self.ERROR

      return "boolean"

    # Bitwise operators.
    if operator in ("&", "|", "^"):
      if left == right == "boolean":
        return "boolean"

      if left == right == "int":
        return "int"

      self.report_error(
        node,
        f"Bitwise operator '{operator}' requires "
        f"two int operands or two boolean operands."
      )
      return self.ERROR

    return self.ERROR

  # --------------------------------------------------
  # Symbol Table Output
  # --------------------------------------------------
  def print_symbol_table(self):
    print("\n========== SYMBOL TABLE ==========")
    for scope in self.symbol_table.scopes:
      print(f"\nScope: {scope.name}")
      print(f"Kind: {scope.kind}")

      if not scope.symbols:
        print("  (empty)")
        continue

      for symbol in scope.symbols:
        print(
          f"  Name: {symbol.name}, "
          f"Kind: {symbol.kind}, "
          f"Type: {symbol.data_type}, "
          f"Line: {symbol.line}, "
          f"Column: {symbol.column}"
        )
        if symbol.kind == "method":
          print(
            f"    Parameters: "
            f"{symbol.parameter_types}"
          )

  # --------------------------------------------------
  # Public API
  # --------------------------------------------------
  def analyze(self):
    self.errors = []
    self.has_main = False
    self.analyze_program()

    if self.errors:
      print("\nSemantic Analysis Failed.")
      for error in self.errors:
        print(error)

      # Print partial symbol table for debugging.
      self.print_symbol_table()
      return False

    print(
      "\nSemantic Analysis Successful. "
      "Program is valid."
    )

    self.print_symbol_table()

    print("\n========== ANNOTATED PARSE TREE ==========")
    self.tree.print_tree()

    return True

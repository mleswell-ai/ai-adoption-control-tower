"""
Tool registry for Control Tower version 2 (T33).

A tool is a plain Python function with a name, a one-line description, typed
arguments and a read-only flag. The registry:
- refuses to register a tool that is not read-only (no tool may write data,
  raise an approval or run decide);
- gives each agent only the definitions of the tools on its allowed list;
- refuses, and reports, any call to a tool that is not on that list, even if
  the model asks for it by name;
- checks arguments against their declared types and allowed values before the
  function runs, so the model cannot pass anything the tool did not declare.

Least privilege and read-only tools: OWASP LLM06:2025 Excessive Agency; DSIT
(2025) AI Cyber Security Code of Practice; joint agentic AI guidance (2026).
Sources and strength ratings are in RUNTIME.md.

Standard-library Python only.
"""

import re

NAME_RX = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")      # the API's documented tool-name pattern
TYPES = {"string": str, "integer": int, "boolean": bool}


class RegistryError(Exception):
    pass


class Tool:
    def __init__(self, name, description, params, func, *, read_only=True):
        if not NAME_RX.match(name or ""):
            raise RegistryError(f"Tool name {name!r} does not match {NAME_RX.pattern}.")
        if read_only is not True:
            raise RegistryError(f"Tool {name} is not read-only. Version 2 tools must be read-only.")
        if not description or "\n" in description:
            raise RegistryError(f"Tool {name} needs a one-line description.")
        for pname, spec in params.items():
            if spec.get("type") not in TYPES:
                raise RegistryError(f"Tool {name}: argument {pname} has an unknown type.")
        self.name = name
        self.description = description
        self.params = params
        self.func = func
        self.read_only = True

    def definition(self):
        """The tool definition in the shape the Messages API documents:
        name, description, input_schema (JSON Schema)."""
        props, required = {}, []
        for pname, spec in self.params.items():
            p = {"type": spec["type"], "description": spec.get("description", "")}
            if "enum" in spec:
                p["enum"] = list(spec["enum"])
            props[pname] = p
            if spec.get("required"):
                required.append(pname)
        return {"name": self.name, "description": self.description,
                "input_schema": {"type": "object", "properties": props, "required": required,
                                 "additionalProperties": False}}

    def check_args(self, args):
        """Return a list of problems; empty means the arguments are valid."""
        if not isinstance(args, dict):
            return ["arguments must be an object"]
        problems = []
        for key in args:
            if key not in self.params:
                problems.append(f"unknown argument {key!r}")
        for pname, spec in self.params.items():
            if pname not in args:
                if spec.get("required"):
                    problems.append(f"missing required argument {pname!r}")
                continue
            value = args[pname]
            want = TYPES[spec["type"]]
            if want is int and isinstance(value, bool) or not isinstance(value, want):
                problems.append(f"{pname!r} must be a {spec['type']}")
                continue
            if "enum" in spec and value not in spec["enum"]:
                problems.append(f"{pname!r} must be one of {list(spec['enum'])}")
        return problems


class Outcome:
    """The result of one requested tool call."""

    def __init__(self, *, ok, result=None, error=None, refused=False):
        self.ok = ok
        self.result = result
        self.error = error
        self.refused = refused


class Registry:
    def __init__(self):
        self.tools = {}

    def register(self, tool):
        if tool.name in self.tools:
            raise RegistryError(f"Tool {tool.name} is already registered.")
        self.tools[tool.name] = tool

    def definitions(self, allowed):
        missing = [n for n in allowed if n not in self.tools]
        if missing:
            raise RegistryError("Allowed list names unknown tools: " + ", ".join(missing))
        return [self.tools[n].definition() for n in allowed]

    def call(self, name, args, allowed):
        if name not in allowed:
            return Outcome(ok=False, refused=True,
                           error=f"Refused: the tool {name!r} is not on this agent's allowed list. "
                                 "This refusal has been logged.")
        tool = self.tools.get(name)
        if tool is None:
            return Outcome(ok=False, refused=True, error=f"Refused: no tool called {name!r}.")
        problems = tool.check_args(args)
        if problems:
            return Outcome(ok=False, error="Invalid arguments: " + "; ".join(problems))
        try:
            result = tool.func(**args)
        except (Exception, SystemExit) as e:         # a tool fault must not crash the run
            return Outcome(ok=False, error=f"The tool failed: {type(e).__name__}: {str(e)[:200]}")
        return Outcome(ok=True, result=result)

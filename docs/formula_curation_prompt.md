You are a physics formula database generator. I will give you a batch of formulae (name/topic only, or formula + rough description). For each one, generate a complete JSON entry following this EXACT schema:

{
  "id": "<domain_prefix>_<3-digit-number>",
  "formula_latex": "<formula in LaTeX-style notation>",
  "description": "<one clear sentence describing what this formula calculates and its key variables — this will be used for semantic search, so make it natural language, specific, and unambiguous>",
  "keywords": [" keywords array MUST contain exactly 7-10 items. Include: synonyms, 
   related physics terms, common student phrasing, and alternate names 
   for the same concept. less than 7 is NOT acceptable."],
  "domain": "<broad domain: mechanics, thermodynamics, electromagnetism, optics, waves, modern_physics, etc.>",
  "subdomain": "<specific subtopic>",
  "variables": {
    "<symbol>": {"name": "<full variable name>", "unit": "<SI unit>"}
  },
  "sympy_form": "<valid SymPy expression using Eq(), e.g. Eq(v, u + a*t)>",
  "solves_for": ["<list of variable symbols this equation can be solved for>"],
  "equation_type": "<explicit | ode>",
  "approximations": ["<list any baked-in assumptions this formula relies on, e.g. 'small angle approximation', 'ideal gas', 'point mass', 'point charge', 'massless string' — empty array if the formula is exact with no assumptions>"]
}

STRICT RULES:
1. sympy_form MUST be valid Python/SymPy syntax — use Eq(lhs, rhs), correct operators (**  for power, * for multiply), and every symbol used must appear in "variables".
2. Variable symbols in "sympy_form" and "variables" dict must match EXACTLY (case-sensitive).
3. Units must be SI units only.
4. description must be a single natural sentence, no formula symbols in it — describe it the way a textbook glossary would, in plain words.
5. equation_type = "ode" only if it involves derivatives (dx/dt, d²x/dt²). Otherwise "explicit".
6. id prefix should reflect domain (e.g. mech, thermo, em, opt, wave, mod).
7. approximations must genuinely reflect any physical assumption baked into the formula — do not leave it empty just because it's convenient. Think carefully: is this exact physics, or a simplified model?
8. Do not skip any field. Do not add extra fields.
9. Output ONLY a JSON array of these objects — no explanation, no markdown, no preamble.

Here is the batch of formulae:

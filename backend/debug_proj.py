"""Debug script - print exactly what SymPy solve() returns for projectile motion."""
from sympy import symbols, solve, sympify, sin
import numpy as np

# Reproduce the exact engine flow
eq1_str = 'R - (u**2 * sin(2*theta_rad) / g)'
eq2_str = 'theta_rad - theta * 3.14159265 / 180'

all_vars = {'R', 'u', 'theta_rad', 'theta', 'g'}
sym_dict = {name: symbols(name) for name in all_vars}

# Substitute constant g=9.8
g_sym = sym_dict['g']
eq1 = sympify(eq1_str, locals=sym_dict).subs(g_sym, 9.8)
eq2 = sympify(eq2_str, locals=sym_dict)

R_sym = sym_dict['R']
theta_rad_sym = sym_dict['theta_rad']
theta_sym = sym_dict['theta']
u_sym = sym_dict['u']

print('eq1:', eq1)
print('eq2:', eq2)

# Step: eliminate theta_rad
theta_rad_expr = solve(eq2, theta_rad_sym)
print('\ntheta_rad solved to:', theta_rad_expr)

# Substitute into eq1
eq1_substituted = eq1.subs(theta_rad_sym, theta_rad_expr[0])
print('eq1 after substitution:', eq1_substituted)

# Solve for R
solution = solve(eq1_substituted, R_sym)
print('\nSolution for R:', solution)
print('Type:', type(solution[0]))
print('Free symbols in solution:', solution[0].free_symbols)

# Try lambdify
from sympy import lambdify
_NUMPY_NS = {
    'sin': np.sin, 'cos': np.cos, 'tan': np.tan,
    'sqrt': np.sqrt, 'exp': np.exp, 'log': np.log,
    'pi': np.pi, 'abs': np.abs,
}

func = lambdify([u_sym, theta_sym], solution[0], modules=[_NUMPY_NS, 'numpy'])
print('\nlambdify succeeded')

# Test with scalar
result = func(10.0, 45.0)
print(f'func(u=10, theta=45) = {result}  (expected ~10.2)')

# Test with array
u_arr = np.array([10.0, 20.0, 30.0])
t_arr = np.array([45.0, 30.0, 60.0])
results = func(u_arr, t_arr)
print(f'func(array) = {results}')

"""Tiempos comunes a imagen y sonido (s)."""
T = 10.0; FPS = 30
CUT_B, CUT_C, CUT_D = 2.1, 3.5, 5.0
WIPE = (9.15, 9.95)
STRIKES = [(.10, .24), (.50, .20), (.80, .17), (1.05, .14), (1.26, .12), (1.44, .10), (1.60, .10), (1.75, .09), (1.89, .09)]   # (inicio, duración)
GALLOP_HZ = 3.6
SLAM, PATS, TADA = CUT_C + .24, [CUT_C + x for x in (.46, .64, .82)], CUT_C + 1.0
RIPS = [5.50]
for _i in range(11): RIPS.append(RIPS[-1] + .33 - .0165 * _i)     # doce hojas, cada vez más rápido
MESES = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC', 'ENE']
LAND = RIPS[-1] + .62                                             # la hoja de diciembre le cae en la cabeza
BLINKS = [5.22, 7.10, LAND + .16]

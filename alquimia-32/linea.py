"""Calendario común a imagen y sonido (s)."""
T = 12.0
LLUVIA = (3.6, 5.2, 10.2, 11.4)          # deja de llover entre a y b; vuelve entre c y d
NUBES = (3.9, 5.9, 9.3, 10.9)            # se abren · se cierran
LUNA = (4.3, 6.7, 9.3, 11.0)             # sube · se esconde
ALAS = (5.9, 6.9, 10.0, 10.9)            # se abren · se cierran
POLLOS = [(6.75, 9.95), (7.05, 10.05), (7.40, 9.85)]   # medio, izquierdo, derecho: (asoma, se esconde)
PIOS = [(6.95, 0), (7.25, 1), (7.60, 2), (8.15, 0), (8.35, 2), (8.80, 1), (9.35, 0)]      # (s, polluelo)
GOTEO = [(5.35, 0), (6.35, 1), (7.95, 2)]               # gotas que quedan en las hojas

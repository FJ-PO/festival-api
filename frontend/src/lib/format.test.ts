import { describe, expect, test } from 'vitest'
import { dateRange, hour, longDay, shortTown } from './format'

describe('formato de fechas y textos', () => {
  test('un solo día', () => {
    expect(dateRange('2027-05-08', '2027-05-08')).toBe('8 mayo 2027')
  })

  test('varios días del mismo mes', () => {
    expect(dateRange('2027-05-08', '2027-05-09')).toBe('8–9 mayo 2027')
  })

  test('días de meses distintos', () => {
    expect(dateRange('2027-05-31', '2027-06-01')).toBe('31 may – 1 jun 2027')
  })

  test('día de la semana en español', () => {
    expect(longDay('2027-05-08')).toBe('sábado 8 de mayo')
  })

  test('extrae la hora', () => {
    expect(hour('2027-05-08T22:30:00')).toBe('22:30')
  })

  test('acorta el nombre del municipio', () => {
    expect(shortTown('La Línea de la Concepción')).toBe('La Línea')
  })
})

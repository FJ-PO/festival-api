// @vitest-environment jsdom
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, test } from 'vitest'
import Markdown from './Markdown'

const render = (source: string) => renderToStaticMarkup(<Markdown source={source} />)

describe('Markdown', () => {
  test('convierte Markdown en HTML', () => {
    expect(render('**hola**')).toContain('<strong>hola</strong>')
  })

  test('elimina scripts (XSS)', () => {
    expect(render('texto <script>alert(1)</script>')).not.toContain('<script')
  })

  test('elimina manejadores de eventos (XSS)', () => {
    expect(render('<img src="x" onerror="alert(1)">')).not.toContain('onerror')
  })

  test('elimina enlaces javascript:', () => {
    expect(render('[pincha](javascript:alert(1))')).not.toContain('javascript:')
  })
})

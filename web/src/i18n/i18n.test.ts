import { describe, expect, it } from 'vitest'

import { en } from './en'
import { catalogs, pickLocale } from './locale'
import { de } from './de'
import { es } from './es'
import { sl } from './sl'
import { errorCodes, kindLabel, plural, toErrorCode } from './types'

describe('pickLocale', () => {
  it('lets ?lang= override the browser, including regional tags', () => {
    expect(pickLocale('?lang=es', ['de-DE'])).toBe('es')
    expect(pickLocale('?lang=de-AT', ['en'])).toBe('de')
    expect(pickLocale('?lang=es-MX', ['en'])).toBe('es')
    expect(pickLocale('?lang=SL', ['en'])).toBe('sl')
    expect(pickLocale('?lang=de_AT', ['en'])).toBe('de')
  })

  it('falls back to English when ?lang= names a language the page does not have', () => {
    expect(pickLocale('?lang=fr', ['de-DE'])).toBe('en')
    expect(pickLocale('?lang=constructor', ['de'])).toBe('en')
    expect(pickLocale('?lang=__proto__', ['es'])).toBe('en')
  })

  it('ignores an empty ?lang= and walks navigator.languages', () => {
    expect(pickLocale('?lang=', ['fr-FR', 'de-AT', 'en'])).toBe('de')
    expect(pickLocale('', ['es-MX'])).toBe('es')
    expect(pickLocale('', ['zh-CN', 'sl-SI'])).toBe('sl')
    expect(pickLocale('', ['ja'])).toBe('en')
  })
})

describe('plural', () => {
  it('uses English one and other', () => {
    expect(en.steps.relatedTopics(1)).toBe('Found 1 related topic')
    expect(en.steps.relatedTopics(2)).toBe('Found 2 related topics')
    expect(en.steps.results(1)).toBe('1 result')
    expect(en.steps.pickedLinks(1)).toBe('Picked the best link')
  })

  it('uses Spanish one and other', () => {
    expect(es.steps.relatedTopics(1)).toBe('1 tema relacionado encontrado')
    expect(es.steps.relatedTopics(2)).toBe('2 temas relacionados encontrados')
    expect(es.steps.plannedSearches(1)).toBe('1 búsqueda planificada')
  })

  it('uses German one and other, including Treffer which does not change', () => {
    expect(de.steps.relatedTopics(1)).toBe('1 verwandtes Thema gefunden')
    expect(de.steps.relatedTopics(2)).toBe('2 verwandte Themen gefunden')
    expect(de.steps.results(1)).toBe('1 Treffer')
    expect(de.steps.results(2)).toBe('2 Treffer')
  })

  it('uses Slovenian one, two, few and other', () => {
    expect(sl.steps.relatedTopics(1)).toBe('Najdena 1 sorodna tema')
    expect(sl.steps.relatedTopics(2)).toBe('Najdeni 2 sorodni temi')
    expect(sl.steps.relatedTopics(3)).toBe('Najdene 3 sorodne teme')
    expect(sl.steps.relatedTopics(5)).toBe('Najdenih 5 sorodnih tem')
    expect(sl.steps.results(1)).toBe('1 zadetek')
    expect(sl.steps.results(2)).toBe('2 zadetka')
    expect(sl.steps.results(3)).toBe('3 zadetki')
    expect(sl.steps.results(5)).toBe('5 zadetkov')
    expect(plural('sl', 2, { one: '{n} one', two: '{n} two', few: '{n} few', other: '{n} other' })).toBe('2 two')
  })
})

describe('catalogs', () => {
  it('gives every language every error text and UI string', () => {
    for (const [locale, messages] of Object.entries(catalogs)) {
      expect(messages.pageTitle, locale).toBeTruthy()
      expect(messages.pageDescription, locale).toBeTruthy()
      expect(messages.brandName, locale).toBeTruthy()
      expect(messages.languageLabel, locale).toBeTruthy()
      expect(messages.languageNames.en, locale).toBeTruthy()
      expect(messages.languageNames.sl, locale).toBeTruthy()
      expect(messages.languageNames.de, locale).toBeTruthy()
      expect(messages.languageNames.es, locale).toBeTruthy()
      expect(messages.logToggle(4), locale).toContain('4')
      expect(messages.showLog, locale).toBeTruthy()
      expect(messages.hideLog, locale).toBeTruthy()
      expect(messages.statusBarLabel, locale).toBeTruthy()
      expect(messages.runSummary(3, 2), locale).toContain('3')
      expect(messages.runSummary(3, 2), locale).toContain('2')
      expect(messages.runFailed, locale).toBeTruthy()
      expect(messages.closeToast, locale).toBeTruthy()
      expect(messages.notificationsLabel, locale).toBeTruthy()
      expect(messages.opensInNewTab, locale).toBeTruthy()
      expect(messages.expandSteps, locale).toBeTruthy()
      expect(messages.collapseSteps, locale).toBeTruthy()
      expect(messages.completedSteps(3), locale).toContain('3')
      expect(messages.sourcesHeading(10), locale).toContain('10')
      expect(messages.showAllSources(10), locale).toContain('10')
      expect(messages.showFewerSources, locale).toBeTruthy()
      expect(messages.sourcesPanelLabel, locale).toBeTruthy()
      expect(messages.closeSources, locale).toBeTruthy()
      expect(messages.fetchStatus.reading, locale).toBeTruthy()
      expect(messages.fetchStatus.read, locale).toBeTruthy()
      expect(messages.fetchStatus.failed, locale).toBeTruthy()
      expect(messages.fetchStatus.skipped_video, locale).toBeTruthy()
      expect(messages.fetchStatus.not_fetched, locale).toBeTruthy()
      expect(messages.backToGuide, locale).toBeTruthy()
      expect(messages.backToSummary, locale).toBeTruthy()
      expect(messages.copyMarkdown, locale).toBeTruthy()
      expect(messages.copied, locale).toBeTruthy()
      expect(messages.openOriginal, locale).toBeTruthy()
      expect(messages.sourceFailedTitle, locale).toBeTruthy()
      expect(messages.sourceFailedFallback, locale).toBeTruthy()
      expect(messages.sourceSkippedVideo, locale).toBeTruthy()
      expect(messages.sourceNotFetched, locale).toBeTruthy()
      expect(messages.sourceEmptyMarkdown, locale).toBeTruthy()
      expect(messages.sourceReading, locale).toBeTruthy()
      expect(messages.oneStep, locale).toBeTruthy()
      expect(messages.allSteps, locale).toBeTruthy()
      expect(messages.guideViewLabel, locale).toBeTruthy()
      expect(messages.stepOf(2, 6), locale).toContain('2')
      expect(messages.stepOf(2, 6), locale).toContain('6')
      expect(messages.stepsCount(6), locale).toContain('6')
      expect(messages.previousStep, locale).toBeTruthy()
      expect(messages.nextStep, locale).toBeTruthy()
      expect(messages.goToStep(3), locale).toContain('3')
      for (const code of errorCodes) {
        expect(messages.errors[code].title, `${locale} ${code}`).toBeTruthy()
        expect(messages.errors[code].description, `${locale} ${code}`).toBeTruthy()
      }
    }
  })

  it('uses Slovenian plurals for the collapsed research-steps line', () => {
    expect(sl.completedSteps(1)).toBe('1 korak iskanja')
    expect(sl.completedSteps(2)).toBe('2 koraka iskanja')
    expect(sl.completedSteps(3)).toBe('3 koraki iskanja')
    expect(sl.completedSteps(5)).toBe('5 korakov iskanja')
  })

  it('uses Slovenian plurals for show-all sources', () => {
    expect(sl.showAllSources(1)).toBe('Prikaži 1 vir')
    expect(sl.showAllSources(2)).toBe('Prikaži 2 vira')
    expect(sl.showAllSources(102)).toBe('Prikaži 102 vira')
    expect(sl.showAllSources(3)).toBe('Prikaži vse 3 vire')
    expect(sl.showAllSources(10)).toBe('Prikaži vseh 10 virov')
  })

  it('uses Slovenian plurals for guide step counts', () => {
    expect(sl.stepOf(2, 6)).toBe('Korak 2 od 6')
    expect(sl.stepsCount(1)).toBe('1 korak')
    expect(sl.stepsCount(2)).toBe('2 koraka')
    expect(sl.stepsCount(3)).toBe('3 koraki')
    expect(sl.stepsCount(6)).toBe('6 korakov')
  })

  it('maps unknown error codes and link kinds to a safe fallback', () => {
    expect(toErrorCode('gateway_auth')).toBe('gateway_auth')
    expect(toErrorCode('not-a-code')).toBe('error')
    expect(toErrorCode(undefined)).toBe('error')
    expect(kindLabel(en.kinds, 'tutorial')).toBe('Tutorial')
    expect(kindLabel(en.kinds, 'podcast')).toBe('Other')
    expect(kindLabel(en.kinds, 'toString')).toBe('Other')
  })
})

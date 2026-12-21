import { plural, type Messages } from './types'

export const es: Messages = {
  pageTitle: 'Investigación',
  pageDescription: 'Encuentra los mejores artículos y documentación para aprender cualquier tema.',
  brandName: 'Ostra',
  languageLabel: 'Idioma',
  languageNames: { en: 'EN', sl: 'SL', de: 'DE', es: 'ES' },
  topicLabel: 'Tema',
  placeholder: '¿Qué quieres aprender?',
  search: 'Buscar',
  searching: 'Buscando…',
  intro: 'Escribe cualquier tema y el agente buscará en la web los mejores artículos y documentación para aprenderlo.',
  logToggle: (n) => `Registro · ${n}`,
  showLog: 'Mostrar registro',
  hideLog: 'Ocultar registro',
  statusBarLabel: 'Estado de la investigación',
  runSummary: (steps, sources) =>
    plural('es', steps, {
      one: '{n} paso de investigación',
      other: '{n} pasos de investigación',
    }) +
    (sources > 0
      ? ` · ${plural('es', sources, { one: '{n} fuente', other: '{n} fuentes' })}`
      : ''),
  runFailed: 'La investigación falló',
  stages: {
    exploring: 'Buscando temas relacionados',
    planning: 'Planificando búsquedas',
    searching: 'Buscando en la web',
    searchingProgress: (done, total) => `Buscando en la web · ${done} de ${total}`,
    ranking: 'Eligiendo los mejores enlaces',
    reading: 'Leyendo las mejores páginas',
    readingProgress: (done, total) => `Leyendo las mejores páginas · ${done} de ${total}`,
    writing: 'Escribiendo la respuesta',
  },
  steps: {
    relatedTopics: (n) =>
      plural('es', n, { one: '{n} tema relacionado encontrado', other: '{n} temas relacionados encontrados' }),
    plannedSearches: (n) => plural('es', n, { one: '{n} búsqueda planificada', other: '{n} búsquedas planificadas' }),
    searched: (query) => `Búsqueda: “${query}”`,
    results: (n) => plural('es', n, { one: '{n} resultado', other: '{n} resultados' }),
    pickedLinks: (n) => plural('es', n, { one: 'Elegido el mejor enlace', other: 'Elegidos los {n} mejores enlaces' }),
    readPage: (host) => `Leído ${host}`,
    readOk: 'ok',
    readFailed: 'falló',
  },
  relatedTopicsLabel: 'Temas relacionados',
  nextTopicsLabel: 'Temas siguientes',
  sourcesLabel: 'Fuentes',
  sourcesHeading: (n) => `Fuentes · ${n}`,
  showAllSources: (n) =>
    plural('es', n, { one: 'Mostrar {n} fuente', other: 'Mostrar las {n} fuentes' }),
  showFewerSources: 'Mostrar menos fuentes',
  sourcesPanelLabel: 'Fuentes',
  closeSources: 'Cerrar fuentes',
  fetchStatus: {
    reading: 'Leyendo',
    read: 'Leído',
    failed: 'Falló',
    skipped_video: 'Vídeo',
    not_fetched: 'No obtenido',
  },
  tryThisLabel: 'Prueba esto',
  completedSteps: (n) =>
    plural('es', n, { one: '{n} paso de investigación', other: '{n} pasos de investigación' }),
  expandSteps: 'Mostrar pasos de investigación',
  collapseSteps: 'Ocultar pasos de investigación',
  oneStep: 'Un paso',
  allSteps: 'Todos los pasos',
  guideViewLabel: 'Vista de la guía',
  stepOf: (current, total) => `Paso ${current} de ${total}`,
  stepsCount: (n) => plural('es', n, { one: '{n} paso', other: '{n} pasos' }),
  previousStep: '← Anterior',
  nextStep: 'Siguiente →',
  goToStep: (n) => `Ir al paso ${n}`,
  citationLabel: (n) => `Ir a la fuente ${n}`,
  searchTopic: (topic) => `Buscar “${topic}”`,
  kinds: {
    documentation: 'Documentación',
    tutorial: 'Tutorial',
    article: 'Artículo',
    course: 'Curso',
    video: 'Vídeo',
    reference: 'Referencia',
    other: 'Otro',
  },
  somethingWentWrong: 'Algo salió mal.',
  closeToast: 'Cerrar',
  notificationsLabel: 'Notificaciones',
  opensInNewTab: 'Se abre en una pestaña nueva',
  errors: {
    gateway_auth: {
      title: 'La pasarela de IA rechazó la clave de API',
      description: 'Revisa GATEWAY_API_KEY en .env y reinicia la API.',
    },
    gateway_model: {
      title: 'La pasarela de IA no conoce este modelo',
      description: 'Revisa GATEWAY_MODEL y GATEWAY_BASE_URL en .env.',
    },
    gateway_unreachable: {
      title: 'No se pudo conectar con la pasarela de IA',
      description: 'Revisa GATEWAY_BASE_URL en .env y que la pasarela esté en marcha.',
    },
    gateway_paused: {
      title: 'La pasarela de IA no responde',
      description: 'Ha fallado varias veces seguidas. Inténtalo de nuevo en unos segundos.',
    },
    langfuse_auth: {
      title: 'Langfuse rechazó las claves de API',
      description: 'Revisa LANGFUSE_PUBLIC_KEY y LANGFUSE_SECRET_KEY en .env y reinicia la API.',
    },
    langfuse_unreachable: {
      title: 'No se pudo conectar con Langfuse',
      description: 'Revisa LANGFUSE_BASE_URL en .env y que Langfuse esté en marcha.',
    },
    langfuse_prompt_missing: {
      title: 'Falta un prompt en Langfuse',
      description: 'Ejecuta scripts/upload_prompts.py para añadir los prompts con la etiqueta production.',
    },
    langfuse_error: {
      title: 'Langfuse no pudo enviar un prompt',
      description: 'Revisa LANGFUSE_BASE_URL en .env. El registro de la API tiene los detalles.',
    },
    internal: {
      title: 'El servicio de investigación tuvo un error inesperado',
      description: 'El registro de la API tiene los detalles.',
    },
    service_unreachable: {
      title: 'No se pudo conectar con el servicio de investigación',
      description: 'Comprueba que la API esté en marcha. Si se detiene al arrancar, su registro indica qué ajustes corregir en .env.',
    },
    no_result: {
      title: 'La búsqueda terminó sin ningún enlace',
      description: 'Prueba con un tema distinto o más amplio.',
    },
    error: {
      title: 'La búsqueda se detuvo',
      description: 'El registro de la API tiene los detalles.',
    },
  },
}

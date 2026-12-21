import { plural, type Messages } from './types'

export const en: Messages = {
  pageTitle: 'Research',
  pageDescription: 'Find the best articles and documentation to learn any topic.',
  brandName: 'Ostra',
  languageLabel: 'Language',
  languageNames: { en: 'EN', sl: 'SL', de: 'DE', es: 'ES' },
  topicLabel: 'Topic',
  placeholder: 'What do you want to learn?',
  search: 'Search',
  searching: 'Searching…',
  intro: 'Type any topic and the agent searches the web for the best articles and documentation to learn it.',
  logToggle: (n) => `Log · ${n}`,
  showLog: 'Show log',
  hideLog: 'Hide log',
  statusBarLabel: 'Research status',
  runSummary: (steps, sources) =>
    plural('en', steps, {
      one: '{n} research step',
      other: '{n} research steps',
    }) +
    (sources > 0
      ? ` · ${plural('en', sources, { one: '{n} source', other: '{n} sources' })}`
      : ''),
  stages: {
    exploring: 'Finding related topics',
    planning: 'Planning searches',
    searching: 'Searching the web',
    searchingProgress: (done, total) => `Searching the web · ${done} of ${total}`,
    ranking: 'Picking the best links',
    reading: 'Reading the top pages',
    readingProgress: (done, total) => `Reading the top pages · ${done} of ${total}`,
    writing: 'Writing the answer',
  },
  steps: {
    relatedTopics: (n) => plural('en', n, { one: 'Found {n} related topic', other: 'Found {n} related topics' }),
    plannedSearches: (n) => plural('en', n, { one: 'Planned {n} search', other: 'Planned {n} searches' }),
    searched: (query) => `Searched “${query}”`,
    results: (n) => plural('en', n, { one: '{n} result', other: '{n} results' }),
    pickedLinks: (n) => plural('en', n, { one: 'Picked the best link', other: 'Picked the best {n} links' }),
    readPage: (host) => `Read ${host}`,
    readOk: 'ok',
    readFailed: 'failed',
  },
  relatedTopicsLabel: 'Related topics',
  nextTopicsLabel: 'Next topics',
  sourcesLabel: 'Sources',
  sourcesHeading: (n) => `Sources · ${n}`,
  showAllSources: (n) => plural('en', n, { one: 'Show all {n} source', other: 'Show all {n} sources' }),
  showFewerSources: 'Show fewer sources',
  tryThisLabel: 'Try this',
  completedSteps: (n) => plural('en', n, { one: '{n} research step', other: '{n} research steps' }),
  expandSteps: 'Show research steps',
  collapseSteps: 'Hide research steps',
  oneStep: 'One step',
  allSteps: 'All steps',
  guideViewLabel: 'Guide view',
  stepOf: (current, total) => `Step ${current} of ${total}`,
  stepsCount: (n) => plural('en', n, { one: '{n} step', other: '{n} steps' }),
  previousStep: '← Previous',
  nextStep: 'Next →',
  goToStep: (n) => `Go to step ${n}`,
  citationLabel: (n) => `Go to source ${n}`,
  searchTopic: (topic) => `Search “${topic}”`,
  kinds: {
    documentation: 'Documentation',
    tutorial: 'Tutorial',
    article: 'Article',
    course: 'Course',
    video: 'Video',
    reference: 'Reference',
    other: 'Other',
  },
  somethingWentWrong: 'Something went wrong.',
  closeToast: 'Close',
  notificationsLabel: 'Notifications',
  opensInNewTab: 'Opens in a new tab',
  errors: {
    gateway_auth: {
      title: 'The AI gateway rejected the API key',
      description: 'Check GATEWAY_API_KEY in .env, then restart the API.',
    },
    gateway_model: {
      title: 'The AI gateway does not know this model',
      description: 'Check GATEWAY_MODEL and GATEWAY_BASE_URL in .env.',
    },
    gateway_unreachable: {
      title: 'Could not reach the AI gateway',
      description: 'Check GATEWAY_BASE_URL in .env and that the gateway is running.',
    },
    gateway_paused: {
      title: 'The AI gateway is not answering',
      description: 'It failed several times in a row. Try again in a few seconds.',
    },
    langfuse_auth: {
      title: 'Langfuse rejected the API keys',
      description: 'Check LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in .env, then restart the API.',
    },
    langfuse_unreachable: {
      title: 'Could not reach Langfuse',
      description: 'Check LANGFUSE_BASE_URL in .env and that Langfuse is running.',
    },
    langfuse_prompt_missing: {
      title: 'A prompt is missing in Langfuse',
      description: 'Run scripts/upload_prompts.py to add the prompts with the production label.',
    },
    langfuse_error: {
      title: 'Langfuse could not send a prompt',
      description: 'Check LANGFUSE_BASE_URL in .env. The API log has the details.',
    },
    internal: {
      title: 'The research service hit an unexpected error',
      description: 'The API log has the details.',
    },
    service_unreachable: {
      title: 'Could not reach the research service',
      description: 'Check that the API is running. If it stops on start, its log lists the settings to fix in .env.',
    },
    no_result: {
      title: 'The search finished without any links',
      description: 'Try a different or broader topic.',
    },
    error: {
      title: 'The search stopped',
      description: 'The API log has the details.',
    },
  },
}

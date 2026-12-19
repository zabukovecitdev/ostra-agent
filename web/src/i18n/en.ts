import type { Messages } from './types'

export const en: Messages = {
  somethingWentWrong: 'Something went wrong.',
  closeToast: 'Close',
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

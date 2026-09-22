import { Configuration, SummariesApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const summaryApi = new SummariesApi(configuration)

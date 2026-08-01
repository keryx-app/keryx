import { Configuration, NewsSourcesApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const newsSourcesApi = new NewsSourcesApi(configuration)

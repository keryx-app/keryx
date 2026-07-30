import { Configuration, NewsApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const newsApi = new NewsApi(configuration)

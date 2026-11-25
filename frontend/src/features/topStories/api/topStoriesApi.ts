import { Configuration, TopStoriesApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const topStoriesApi = new TopStoriesApi(configuration)

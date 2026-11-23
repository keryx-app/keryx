import { Configuration, StoriesApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const storiesApi = new StoriesApi(configuration)

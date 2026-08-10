import { Configuration, TagsApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const tagsApi = new TagsApi(configuration)

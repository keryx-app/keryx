import { Configuration, EntitiesApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const entitiesApi = new EntitiesApi(configuration)

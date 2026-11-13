import { BriefingsApi, Configuration } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const briefingsApi = new BriefingsApi(configuration)

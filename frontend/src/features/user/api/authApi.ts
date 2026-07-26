import { AuthenticationApi, Configuration } from '#/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const authApi = new AuthenticationApi(configuration)

import { Configuration, UsersApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

export const usersApi = new UsersApi(configuration)

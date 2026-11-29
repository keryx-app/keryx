import { Configuration, NewsletterApi } from '@/api/openapi'

const configuration = new Configuration({
  basePath: '/api',
  baseOptions: { withCredentials: true },
})

// Public newsletter endpoints: the signed token is the credential.
export const newsletterApi = new NewsletterApi(configuration)

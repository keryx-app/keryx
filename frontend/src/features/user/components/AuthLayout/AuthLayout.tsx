import type { ReactNode } from 'react'
import { Globe, TextAlignStart, TrendingUp } from 'lucide-react'

import logo from '@/assets/logo.png'

export type AuthLayoutProps = {
  title: string
  subtitle: string
  children: ReactNode
  footer: ReactNode
}

const FEATURES = [
  {
    icon: TrendingUp,
    name: 'Top stories',
    detail: ', ranked by how many publishers cover them',
  },
  {
    icon: TextAlignStart,
    name: 'A short TLDR',
    detail: ' of where long-running stories stand',
  },
  {
    icon: Globe,
    name: 'Your feed',
    detail: ', tuned to the topics and regions you follow',
  },
]

/** The log in and sign up page: the form, and a brand panel that sits to
 * its left on wide screens and below it on a phone. */
export const AuthLayout = ({
  title,
  subtitle,
  children,
  footer,
}: AuthLayoutProps) => (
  <div className="flex flex-1 flex-col md:flex-row">
    <section className="flex flex-1 items-center justify-center bg-background px-6 py-10 md:py-16">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-2xl font-bold text-foreground">{title}</h1>
          <p className="text-sm text-muted-foreground">{subtitle}</p>
        </div>
        {children}
        <p className="text-center text-sm text-muted-foreground">{footer}</p>
      </div>
    </section>
    <section
      aria-label="About Keryx"
      className="flex flex-1 flex-col justify-center gap-8 bg-neutral-900 px-6 py-10 text-neutral-50 md:order-first md:px-14 md:py-16 dark:border-border dark:md:border-r"
    >
      <img src={logo} alt="" className="size-12 md:size-16" />
      <div className="flex max-w-md flex-col gap-3">
        <p className="text-2xl leading-tight font-bold md:text-3xl">
          The news that matters to you, all in one feed.
        </p>
        <p className="leading-relaxed text-neutral-400">
          Keryx groups articles from 47 publishers into stories, so you follow
          what happened, not twenty headlines about it.
        </p>
      </div>
      <ul className="flex max-w-md flex-col gap-4">
        {FEATURES.map(({ icon: Icon, name, detail }) => (
          <li key={name} className="flex items-start gap-3.5">
            <Icon aria-hidden className="mt-0.5 size-5 shrink-0 text-gold" />
            <span className="text-[15px] leading-snug">
              <strong className="font-semibold">{name}</strong>
              <span className="text-neutral-400">{detail}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  </div>
)

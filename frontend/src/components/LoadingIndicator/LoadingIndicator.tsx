import { Spinner } from '@/components/ui/spinner'

export type LoadingIndicatorProps = {
  label: string
}

export const LoadingIndicator = ({ label }: LoadingIndicatorProps) => {
  return (
    <div className="flex min-h-[50vh] w-full items-center justify-center gap-2 text-muted-foreground">
      <Spinner />
      <span>{label}</span>
    </div>
  )
}

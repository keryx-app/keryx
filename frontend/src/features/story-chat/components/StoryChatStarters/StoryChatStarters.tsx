export const STARTERS = [
  "What's the background?",
  'What changed most recently?',
  'Who are the key players?',
] as const

export type StoryChatStartersProps = {
  onPick: (question: string) => void
}

/** The empty chat: three questions to start with. */
export const StoryChatStarters = ({ onPick }: StoryChatStartersProps) => (
  <div className="flex flex-col gap-3">
    <p className="text-sm text-muted-foreground">
      Start with one of these, or ask your own.
    </p>
    <ul className="flex flex-col gap-2">
      {STARTERS.map((question) => (
        <li key={question}>
          <button
            type="button"
            onClick={() => onPick(question)}
            className="min-h-11 w-full rounded-lg border border-border bg-background px-3.5 py-2.5 text-left text-sm hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {question}
          </button>
        </li>
      ))}
    </ul>
  </div>
)

---
name: react-component
description: Use when creating a new React component, scaffolding component files, or adding tests or hooks for a component in this repo. Enforces the folder structure, index.tsx export, colocated spec file, functional-component style, and separation of business logic into hooks.
---

# React Component Conventions

Follow these rules whenever creating or restructuring a React component.

## Folder structure

One folder per component, named in PascalCase after the component:

```
src/components/MyComponent/
├── index.tsx           # re-export only
├── MyComponent.tsx     # the component
├── MyComponent.spec.tsx
└── useMyComponent.ts   # only if there is business logic
```

## Where it lives and what it may import

Pick the location before writing code:

- Used by one feature → `src/features/<feature>/components/MyComponent/`
- Feature-agnostic and reused (layout, generic UI) → `src/components/MyComponent/`

Imports follow the Bulletproof React direction, which ESLint enforces (`import/no-restricted-paths`):

- A component in `src/components` may import only shared code (`@/api`, `@/components`, `@/hooks`, `@/lib`, `@/utils`). Never `@/features/*` or `@/routes/*`.
- A component in `src/features/<x>` may import shared code and files inside `src/features/<x>`. Never another feature, including the paths in its spec's `vi.mock` calls (lint doesn't check `vi.mock` strings, so check these by hand).
- If the component needs data or UI that another feature owns, don't import it. Take it as a prop or a `ReactNode` slot and let the route compose the two (e.g. `UserMenu`'s `menuItems` prop, filled by `routes/__root.tsx`).
- Never add `eslint-disable` for `import/no-restricted-paths`. If lint flags an import, the component is in the wrong layer or needs a slot.

## index.tsx

Contains only re-exports. No logic, no JSX.

```tsx
export { MyComponent } from './MyComponent';
export type { MyComponentProps } from './MyComponent';
```

This lets consumers write `import { MyComponent } from '@/components/MyComponent'`.

## The component

Functional components only. No classes. Use named exports, not default.

```tsx
export type MyComponentProps = {
  userId: string;
  onSelect: (id: string) => void;
};

export const MyComponent = ({ userId, onSelect }: MyComponentProps) => {
  const { items, isLoading, selectItem } = useMyComponent({ userId, onSelect });

  if (isLoading) return <Spinner />;

  return (
    <ul>
      {items.map((item) => (
        <li key={item.id} onClick={() => selectItem(item.id)}>
          {item.label}
        </li>
      ))}
    </ul>
  );
};
```

The component body should read as markup plus trivial conditionals. If you find yourself writing `useEffect`, data fetching, reducers, derived-state calculations, or event handlers with more than one statement, that belongs in a hook.

## Hooks

Business logic lives in a hook colocated in the component folder, named `use<ComponentName>.ts`. It takes the component's inputs and returns the state and callbacks the component renders.

```ts
export const useMyComponent = ({ userId, onSelect }: UseMyComponentArgs) => {
  const [items, setItems] = useState<Item[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetchItems(userId).then((result) => {
      setItems(result);
      setIsLoading(false);
    });
  }, [userId]);

  const selectItem = useCallback(
    (id: string) => {
      onSelect(id);
    },
    [onSelect],
  );

  return { items, isLoading, selectItem };
};
```

If a hook is used by more than one component in the same feature, move it to that feature's `hooks/` folder. Move it to `src/hooks/` only when several features need it (e.g. `useCurrentUser`).

## Tests

Every component gets `MyComponent.spec.tsx` in its own folder. Test through the rendered output — query by role and accessible name, not by test IDs or class names.

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { MyComponent } from './MyComponent';

describe('MyComponent', () => {
  it('calls onSelect with the clicked item id', async () => {
    const onSelect = vi.fn();
    render(<MyComponent userId="u1" onSelect={onSelect} />);

    await userEvent.click(await screen.findByText('First item'));

    expect(onSelect).toHaveBeenCalledWith('item-1');
  });
});
```

Cover: the default render, each meaningful prop variation, user interactions, and loading/error/empty states. Test the hook directly only when its logic is complex enough that driving it through the component is impractical.

## Checklist

Before considering a component done:

- [ ] Folder is PascalCase and matches the component name
- [ ] `index.tsx` contains only re-exports
- [ ] Component is a function, named export, props typed and exported
- [ ] No business logic in the component body
- [ ] Hook exists if there is state, effects, or non-trivial handlers
- [ ] `.spec.tsx` exists and covers interactions, not just rendering
- [ ] Lives in the right layer and imports nothing from another feature (`npm run lint` passes with no `eslint-disable`)

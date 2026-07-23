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

If a hook is used by more than one component, move it to a shared `src/hooks/` folder instead.

## Tests

Every component gets `MyComponent.spec.tsx` in its own folder. Test through the rendered output — query by role and accessible name, not by test IDs or class names.

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MyComponent } from './MyComponent';

describe('MyComponent', () => {
  it('calls onSelect with the clicked item id', async () => {
    const onSelect = jest.fn();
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

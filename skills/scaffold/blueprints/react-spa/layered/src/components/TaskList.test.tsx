import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { LocalTaskStore } from '../services/task-store'
import { TaskList } from './TaskList'

describe('TaskList', () => {
  it('adds a task and shows it', async () => {
    const user = userEvent.setup()
    render(<TaskList store={new LocalTaskStore()} />)
    expect(await screen.findByText('No tasks yet.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('New task'), 'Buy milk')
    await user.click(screen.getByRole('button', { name: 'Add' }))

    expect(await screen.findByText('Buy milk')).toBeInTheDocument()
  })

  it('marks a task done and deletes it', async () => {
    const user = userEvent.setup()
    const store = new LocalTaskStore()
    await store.create('Walk the dog')
    render(<TaskList store={store} />)

    await user.click(await screen.findByRole('checkbox', { name: 'Mark Walk the dog done' }))
    expect(screen.getByRole('checkbox', { name: 'Mark Walk the dog done' })).toBeChecked()

    await user.click(screen.getByRole('button', { name: 'Delete Walk the dog' }))
    expect(screen.queryByText('Walk the dog')).not.toBeInTheDocument()
  })

  it('keeps the typed title when saving fails', async () => {
    const user = userEvent.setup()
    render(<TaskList store={new LocalTaskStore()} />)
    const input = await screen.findByLabelText('New task')
    await user.type(input, '   ')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Title is required')
    expect(input).toHaveValue('   ')
  })

  it('shows an error for an empty title', async () => {
    const user = userEvent.setup()
    render(<TaskList store={new LocalTaskStore()} />)
    await user.click(await screen.findByRole('button', { name: 'Add' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Title is required')
  })
})

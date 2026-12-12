import { TaskList } from './features/tasks/TaskList'
import { createTaskStore } from './features/tasks/task.store'

// Set VITE_API_URL (see .env.example) to use a real API instead of the browser's localStorage.
const store = createTaskStore(import.meta.env.VITE_API_URL)

const APP_NAME = '{{PROJECT_NAME}}'

export default function App() {
  return (
    <main>
      <h1>{APP_NAME}</h1>
      <TaskList store={store} />
    </main>
  )
}

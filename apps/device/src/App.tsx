import './index.css'
import { DeviceScreen } from './components/layout/DeviceScreen'
import { useDeviceController } from './hooks/useDeviceController'

export default function App() {
  const { layout, connected, handleAction } = useDeviceController()

  return (
    <DeviceScreen layout={layout} connected={connected} onAction={handleAction} />
  )
}

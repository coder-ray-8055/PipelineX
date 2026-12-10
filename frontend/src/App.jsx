import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { MotionConfig } from 'motion/react'
import { Layout } from './components/Layout'
import Home from './pages/Home'
import Workspace from './pages/Workspace'
import DatasetWorkspace from './pages/DatasetWorkspace'
import { CleaningWorkspace } from './pages/CleaningWorkspace'

import { Docs, About, NotFound, Diagnostics } from './pages/Info'

const ExplorationWorkspace = lazy(() => import('./pages/ExplorationWorkspace').then(module => ({ default: module.ExplorationWorkspace })))

export default function App() {
  return <MotionConfig reducedMotion="user"><BrowserRouter><Routes>
    <Route element={<Layout />}>
      <Route index element={<Home />} />
      <Route path="workspace" element={<Workspace />} /><Route path="workspace/data" element={<DatasetWorkspace />} />
      <Route path="workspace/data/:datasetId/improve" element={<CleaningWorkspace />} />
      <Route path="workspace/data/:datasetId/explore" element={<Suspense fallback={<p className="shell notice" role="status">Opening exploration…</p>}><ExplorationWorkspace /></Suspense>} />
      <Route path="docs" element={<Docs />} />
      <Route path="about" element={<About />} />
      <Route path="*" element={<NotFound />} />
    </Route>
    {import.meta.env.DEV && <Route path="dev/diagnostics" element={<Diagnostics />} />}
  </Routes></BrowserRouter></MotionConfig>
}






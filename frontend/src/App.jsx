import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { MotionConfig } from 'motion/react'
import { Layout } from './components/Layout'
import Home from './pages/Home'
import Workspace from './pages/Workspace'
import DatasetWorkspace from './pages/DatasetWorkspace'
import { CleaningWorkspace } from './pages/CleaningWorkspace'
import PreparationWorkspace from './pages/PreparationWorkspace'

import { Docs, About, NotFound, Diagnostics } from './pages/Info'

const FeatureWorkspace = lazy(() => import('./pages/FeatureWorkspace'))
const AutoMLWorkspace = lazy(() => import('./pages/AutoMLWorkspace'))
const OptimizationWorkspace = lazy(() => import('./pages/OptimizationWorkspace'))
const EvaluationWorkspace = lazy(() => import('./pages/EvaluationWorkspace'))
const ExplainabilityWorkspace = lazy(() => import('./pages/ExplainabilityWorkspace'))
const PipelineWorkspace = lazy(() => import('./pages/PipelineWorkspace'))
const PredictionWorkspace = lazy(() => import('./pages/PredictionWorkspace'))
const ExplorationWorkspace = lazy(() => import('./pages/ExplorationWorkspace').then(module => ({ default: module.ExplorationWorkspace })))

export default function App() {
  return <MotionConfig reducedMotion="user"><BrowserRouter><Routes>
    <Route element={<Layout />}>
      <Route index element={<Home />} />
      <Route path="workspace" element={<Workspace />} /><Route path="workspace/data" element={<DatasetWorkspace />} />
      <Route path="workspace/data/:datasetId/improve" element={<CleaningWorkspace />} />
      <Route path="workspace/data/:datasetId/explore" element={<Suspense fallback={<p className="shell notice" role="status">Opening exploration…</p>}><ExplorationWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/prepare" element={<PreparationWorkspace />} />
      <Route path="workspace/data/:datasetId/pipelines" element={<Suspense fallback={<p className="shell notice" role="status">Opening workflow…</p>}><PipelineWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/features" element={<Suspense fallback={<p className="shell notice" role="status">Opening feature workspace...</p>}><FeatureWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/automl" element={<Suspense fallback={<p className="shell notice" role="status">Opening model workspace…</p>}><AutoMLWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/automl/:sourceId/optimization" element={<Suspense fallback={<p className="shell notice" role="status">Opening optimization…</p>}><OptimizationWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/evaluations" element={<Suspense fallback={<p className="shell notice" role="status">Opening evaluation…</p>}><EvaluationWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/explanations" element={<Suspense fallback={<p className="shell notice" role="status">Opening explanations…</p>}><ExplainabilityWorkspace /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/predictions" element={<Suspense fallback={<p className="shell notice" role="status">Opening predictions…</p>}><PredictionWorkspace key="predict" /></Suspense>} />
      <Route path="workspace/data/:datasetId/versions/:versionId/exports" element={<Suspense fallback={<p className="shell notice" role="status">Opening exports…</p>}><PredictionWorkspace key="export" exportOnly /></Suspense>} />
      <Route path="docs" element={<Docs />} />
      <Route path="about" element={<About />} />
      <Route path="*" element={<NotFound />} />
    </Route>
    {import.meta.env.DEV && <Route path="dev/diagnostics" element={<Diagnostics />} />}
  </Routes></BrowserRouter></MotionConfig>
}

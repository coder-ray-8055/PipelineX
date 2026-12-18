import { datasetRequest } from './datasets'

export const pipelineRequest = (dataset, suffix = '', method = 'GET', body) =>
  datasetRequest('/' + dataset + '/pipelines' + suffix, {
    method, ...(body === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }),
  })

export const requestId = () => crypto.randomUUID().replace(/-/g, '')

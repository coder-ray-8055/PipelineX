import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, ArrowLeft, Check, Compass, Info } from 'lucide-react'
import { steps, choiceLabel, readPreferences, storageKey } from './workspaceChoices'

export default function Workspace() {
  const [params] = useSearchParams()
  const project = params.get('project')
  const [index, setIndex] = useState(0)
  const [choices, setChoices] = useState(() => {
    try { return readPreferences(window.localStorage) } catch { return {} }
  })
  const [error, setError] = useState(false)
  const [saved, setSaved] = useState(false)
  const heading = useRef(null)
  const interacted = useRef(false)
  const step = steps[index]

  useEffect(() => {
    if (interacted.current) heading.current.focus()
  }, [index])

  function goTo(next) {
    interacted.current = true
    setError(false)
    setIndex(next)
  }

  function continueSetup(event) {
    event.preventDefault()
    if (!choiceLabel(step, choices[step.id])) {
      setError(true)
      event.currentTarget.querySelector('input').focus()
      return
    }
    if (index === steps.length - 1) {
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(choices))
        setSaved(true)
      } catch { setSaved(false) }
    }
    goTo(index + 1)
  }

  return <section className="workspace shell">
    <p className="eyebrow"><Compass size={15}/> Workspace setup</p>
    <div className="progress" role="progressbar" aria-label="Workspace setup progress"
      aria-valuemin={1} aria-valuemax={steps.length} aria-valuenow={Math.min(index + 1, steps.length)}
      aria-valuetext={step ? 'Step ' + (index + 1) + ' of ' + steps.length : 'Setup complete'}>{steps.map(({ id }, number) => <span key={id} className={number <= index ? 'reached' : ''}/>)}</div>
    {step ? <form onSubmit={continueSetup}>
      <p className="step-label">Step {index + 1} of {steps.length}</p>
      <h1 ref={heading} tabIndex={-1} id="workspace-heading">{step.title}</h1>
      <p className="section-lead">Choose one option to continue.</p>
      <fieldset aria-labelledby="workspace-heading" aria-describedby={error ? 'workspace-error' : undefined}>
        {step.options.map(([id, label, description]) => <label className="choice" key={id}>
          <input type="radio" name={step.id} value={id} checked={choices[step.id] === id} onChange={() => {
            setChoices(previous => ({ ...previous, [step.id]: id }))
            setError(false)
          }}/>
          <span><strong>{label}</strong><small>{description}</small></span>
        </label>)}
      </fieldset>
      {error && <p role="alert" id="workspace-error" className="error">Choose an option before continuing.</p>}
      <div className="workspace-actions">{index === 0 ? <Link className="button" to="/"><ArrowLeft size={16}/> Home</Link> : <button className="button" type="button" onClick={() => goTo(index - 1)}><ArrowLeft size={16}/> Back</button>}
        <button className="button primary" type="submit">{index === 2 ? 'Review choices' : 'Continue'} <ArrowRight size={17}/></button></div>
    </form> : <div>
      <h1 ref={heading} tabIndex={-1}><Check aria-hidden="true"/> Your workspace plan</h1>
      <p className="section-lead">{saved ? 'Your choices are saved in this browser.' : 'Your choices are available for this visit.'}</p>
      <dl className="summary">{steps.map(item => <div key={item.id}><dt>{item.title}</dt><dd>{choiceLabel(item, choices[item.id])}</dd></div>)}</dl>
      <div className="workspace-actions"><button className="button" onClick={() => goTo(2)}><ArrowLeft size={16}/> Back</button><Link className="button primary" to={project ? '/workspace/data?project='+project : '/projects'} state={{ goal: choices.goal }}>Upload your data <ArrowRight size={17}/></Link></div>
    </div>}
    <p className="notice"><Info size={18}/> <span>After setup, upload a spreadsheet to see what it contains and check for problems. You can review and apply improvements before downloading a new version. Prepare your data and build a model when you are ready.</span></p>
  </section>
}




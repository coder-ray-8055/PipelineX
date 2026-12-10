export const steps = [
  { id: 'goal', title: 'What would you like to do?', options: [
    ['understand', 'Understand my data', 'Discover patterns, problems, and useful information.'],
    ['number', 'Predict a number', 'For example, house prices, sales, salary, or revenue.'],
    ['category', 'Predict a category', 'For example, whether a customer might leave, a message is spam, or a loan was approved.'],
  ] },
  { id: 'condition', title: 'What shape is your data in?', options: [
    ['raw', 'My data needs cleaning', 'Start by checking for missing values and other problems.'],
    ['clean', 'My data is already clean', 'Start with a spreadsheet you have already checked.'],
    ['unsure', "I'm not sure", 'Start with a quick look so you can decide what it needs.'],
  ] },
  { id: 'experience', title: 'How would you like to work?', options: [
    ['guided', 'Guide me automatically', 'Follow a suggested path and review changes along the way.'],
    ['custom', 'Let me choose each step', 'Decide which steps you want to take.'],
  ] },
]
export const storageKey = 'pipelinex.workspace.v1'

export function choiceLabel(step, value) {
  return step.options.find(([id]) => id === value)?.[1]
}

export function readPreferences(storage) {
  try {
    const saved = JSON.parse(storage.getItem(storageKey))
    return Object.fromEntries(steps.flatMap(step =>
      choiceLabel(step, saved?.[step.id]) ? [[step.id, saved[step.id]]] : []
    ))
  } catch {
    return {}
  }
}


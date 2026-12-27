import { useState } from 'react'

const DIET_OPTIONS = [
  { value: 'veg', label: 'Vegetarian', detail: 'No meat or eggs' },
  { value: 'jain', label: 'Jain', detail: 'Jain-friendly choices' },
  { value: 'eggetarian', label: 'Eggetarian', detail: 'Vegetarian with eggs' },
  { value: 'nonveg', label: 'Non-vegetarian', detail: 'All menu options' },
]

const ALLERGEN_OPTIONS = [
  'Peanuts',
  'Tree nuts',
  'Dairy',
  'Gluten',
  'Soy',
  'Eggs',
  'Shellfish',
  'Sesame',
]

function ProfileSetup({ initialProfile, isSubmitting, error, onSubmit }) {
  const [name, setName] = useState(initialProfile?.name || '')
  const [diet, setDiet] = useState(initialProfile?.diet || 'veg')
  const [allergens, setAllergens] = useState(initialProfile?.allergens || [])
  const [city, setCity] = useState(initialProfile?.city || 'Bengaluru')
  const [budget, setBudget] = useState(initialProfile?.budget || 1000)

  function toggleAllergen(allergen) {
    setAllergens((current) => (
      current.includes(allergen)
        ? current.filter((item) => item !== allergen)
        : [...current, allergen]
    ))
  }

  function submit(event) {
    event.preventDefault()
    const cleanCity = city.trim()
    if (!cleanCity || Number(budget) <= 0) return
    onSubmit({
      name: name.trim(),
      diet,
      allergens,
      city: cleanCity,
      budget: Number(budget),
    })
  }

  return (
    <div className="setup-layout">
      <section className="setup-intro">
        <div className="setup-illustration" aria-hidden="true">
          <div className="setup-plate"><span className="plate-leaf leaf-a" /><span className="plate-leaf leaf-b" /><span className="plate-seed" /></div>
          <span className="floating-spark spark-a">✳</span>
          <span className="floating-spark spark-b">✳</span>
          <span className="floating-dot dot-a" />
          <span className="floating-dot dot-b" />
        </div>
        <span className="eyebrow">GOOD FOOD, YOUR WAY</span>
        <h1>A little more you.<br />A lot more delicious.</h1>
        <p>Share a few preferences so Twiggy Genie can look for meals that feel right for you.</p>
        <div className="setup-trust-note">
          <span aria-hidden="true">✓</span>
          Your dietary needs stay with your profile.
        </div>
      </section>

      <form className="profile-card" onSubmit={submit}>
        <div className="profile-card-heading">
          <span className="step-label">LET’S GET TO KNOW YOU</span>
          <h2>Your food profile</h2>
          <p>We’ll use these details to personalize your chat.</p>
        </div>

        <fieldset className="form-section diet-section">
          <legend>How do you eat?</legend>
          <div className="diet-grid">
            {DIET_OPTIONS.map((option) => (
              <label className={`diet-option ${diet === option.value ? 'selected' : ''}`} key={option.value}>
                <input
                  type="radio"
                  name="diet"
                  value={option.value}
                  checked={diet === option.value}
                  onChange={() => setDiet(option.value)}
                />
                <span className="diet-radio" aria-hidden="true" />
                <span className="diet-option-copy">
                  <strong>{option.label}</strong>
                  <small>{option.detail}</small>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="form-section">
          <legend>Any ingredients to avoid?</legend>
          <p className="field-hint">Choose all that apply. You can update these later.</p>
          <div className="allergen-grid">
            {ALLERGEN_OPTIONS.map((allergen) => (
              <label className={`allergen-option ${allergens.includes(allergen) ? 'selected' : ''}`} key={allergen}>
                <input
                  type="checkbox"
                  checked={allergens.includes(allergen)}
                  onChange={() => toggleAllergen(allergen)}
                />
                <span className="custom-checkbox" aria-hidden="true">{allergens.includes(allergen) ? '✓' : ''}</span>
                {allergen}
              </label>
            ))}
          </div>
        </fieldset>

        <label className="field-label name-field" htmlFor="profile-name">
          <span className="field-label-title">What should Twiggy Genie call you? <small>(optional)</small></span>
          <input
            id="profile-name"
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Your first name"
            maxLength={80}
            autoComplete="given-name"
          />
        </label>

        <div className="form-row">
          <label className="field-label" htmlFor="profile-city">
            Your city
            <input
              id="profile-city"
              type="text"
              value={city}
              onChange={(event) => setCity(event.target.value)}
              placeholder="e.g. Bengaluru"
              maxLength={50}
              required
            />
          </label>
          <label className="field-label" htmlFor="profile-budget">
            Meal budget
            <span className="input-with-prefix">
              <span aria-hidden="true">₹</span>
              <input
                id="profile-budget"
                type="number"
                min="1"
                step="1"
                value={budget}
                onChange={(event) => setBudget(event.target.value)}
                required
              />
            </span>
          </label>
        </div>

        {error && <div className="form-error" role="alert">{error}</div>}
        <button className="primary-button setup-submit" type="submit" disabled={isSubmitting || !city.trim() || Number(budget) < 1}>
          {isSubmitting ? <><span className="button-spinner" /> Setting up your profile</> : <>Start a fresh conversation <span aria-hidden="true">→</span></>}
        </button>
        <p className="form-footnote">Your profile is sent securely to the Twiggy Genie backend.</p>
      </form>
    </div>
  )
}

export default ProfileSetup

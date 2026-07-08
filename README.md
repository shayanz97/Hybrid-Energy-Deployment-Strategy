# Hybrid Energy Deployment Strategy

A lightweight conceptual simulation of hybrid energy deployment over one race lap.

The goal of this project is to demonstrate how a simplified energy management strategy can influence vehicle performance over different track sections. The model uses a synthetic race track with straights, corners and braking zones. A basic hybrid system model deploys electrical energy on high-priority straights and recovers energy during braking.

This is not intended to represent a real Formula 1 power unit or a validated vehicle model. It is a compact engineering demo focused on model structure, strategy logic and visualization.

## Key Features

* Synthetic race track divided into multiple segments
* Simplified battery state-of-charge model
* Energy deployment on selected straights
* Energy recovery during braking
* Comparison between no-hybrid, simple-deploy and smart-deploy strategies
* Visualization of speed profile, hybrid power and battery energy over distance

## Motivation

Hybrid energy management is a central topic in modern motorsport. The strategic use of electrical energy can improve acceleration, overtaking potential and lap-time performance. This project provides a small but structured example of how such a strategy can be represented in a simulation-oriented workflow.

## Model Assumptions

* The track is represented by predefined segments
* Each segment has a length, base speed and type
* Hybrid deployment is limited by maximum power and available battery energy
* Energy recovery is only active in braking zones
* Lap-time impact is estimated using a simplified speed correction
* The model is conceptual and does not use real vehicle or power unit data

## Output

![Hybrid Energy Deployment Dashboard](results/hybrid_strategy_dashboard.png)

The simulation generates a dashboard showing:

* Track segment layout over distance
* Vehicle speed profile
* Hybrid deployment and recovery power
* Battery state of charge over one lap
* Estimated lap-time comparison between strategies

## Technologies

* Python
* NumPy
* pandas
* Matplotlib

## Next Development Steps

* Add multiple-lap simulation
* Add different deployment strategies
* Add energy-per-lap constraints
* Include speed-dependent deployment efficiency
* Add a simple optimization routine
* Extend the model toward Simulink or HiL-compatible logic

## Disclaimer

This project is a simplified engineering portfolio demo. It does not represent proprietary motorsport data, real Formula 1 power unit behavior or confidential vehicle information.

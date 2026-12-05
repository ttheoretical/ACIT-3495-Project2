# Load Testing and Performance Evaluation

## Overview

This directory contains the load testing and performance evaluation tools for the Auth Service deployed on AWS EKS as part of ACIT 3495 Project 2.

The objective is to evaluate the application's performance under different workload conditions and observe the behavior of the Kubernetes Horizontal Pod Autoscaler (HPA).

## Prerequisites

- AWS CLI with access to the project2 EKS cluster
- kubectl
- Python 3
- Python virtual environment
- Running Auth Service and HPA
- Kubernetes Metrics Server

## Cluster Configuration

- Cluster: project2
- AWS Region: us-west-2
- Namespace: default
- Target: http://auth-service:5001/login

## Project Files

| File | Description |
|---|---|
| scaling.js | Defines
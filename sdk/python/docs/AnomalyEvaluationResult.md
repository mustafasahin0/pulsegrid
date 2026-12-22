# AnomalyEvaluationResult

Outcome of evaluating one rule. Baseline statistics are None when the window held fewer than two samples (nothing to compare against).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**baseline_mean** | **float** |  | 
**baseline_stddev** | **float** |  | 
**event** | [**AnomalyEventRead**](AnomalyEventRead.md) |  | [optional] 
**is_anomaly** | **bool** |  | 
**metric** | **str** |  | 
**monitor_id** | **int** |  | 
**observed_value** | **float** |  | 
**rule_id** | **int** |  | 
**sample_count** | **int** |  | 
**z_score** | **float** |  | 
**z_score_threshold** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.anomaly_evaluation_result import AnomalyEvaluationResult

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyEvaluationResult from a JSON string
anomaly_evaluation_result_instance = AnomalyEvaluationResult.from_json(json)
# print the JSON string representation of the object
print(AnomalyEvaluationResult.to_json())

# convert the object into a dict
anomaly_evaluation_result_dict = anomaly_evaluation_result_instance.to_dict()
# create an instance of AnomalyEvaluationResult from a dict
anomaly_evaluation_result_from_dict = AnomalyEvaluationResult.from_dict(anomaly_evaluation_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



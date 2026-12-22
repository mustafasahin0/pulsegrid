# AnomalyEvaluateRequest

Optional evaluation body: an explicit observed value (defaults to the monitor's latest recorded latency) and/or a single rule to run.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**observed_value** | **float** |  | [optional] 
**rule_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.anomaly_evaluate_request import AnomalyEvaluateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyEvaluateRequest from a JSON string
anomaly_evaluate_request_instance = AnomalyEvaluateRequest.from_json(json)
# print the JSON string representation of the object
print(AnomalyEvaluateRequest.to_json())

# convert the object into a dict
anomaly_evaluate_request_dict = anomaly_evaluate_request_instance.to_dict()
# create an instance of AnomalyEvaluateRequest from a dict
anomaly_evaluate_request_from_dict = AnomalyEvaluateRequest.from_dict(anomaly_evaluate_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



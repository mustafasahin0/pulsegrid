# AnomalyRuleCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**baseline_window_hours** | **int** |  | [optional] [default to 24]
**metric** | **str** |  | [optional] [default to 'latency_ms']
**monitor_id** | **int** |  | 
**z_score_threshold** | **float** |  | [optional] [default to 3.0]

## Example

```python
from pulsegrid_sdk.models.anomaly_rule_create_request import AnomalyRuleCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyRuleCreateRequest from a JSON string
anomaly_rule_create_request_instance = AnomalyRuleCreateRequest.from_json(json)
# print the JSON string representation of the object
print(AnomalyRuleCreateRequest.to_json())

# convert the object into a dict
anomaly_rule_create_request_dict = anomaly_rule_create_request_instance.to_dict()
# create an instance of AnomalyRuleCreateRequest from a dict
anomaly_rule_create_request_from_dict = AnomalyRuleCreateRequest.from_dict(anomaly_rule_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



# AnomalyRulePatchRequest

Partial update — every column is NOT NULL, so an explicit null on any field is a 422.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**baseline_window_hours** | **int** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**metric** | **str** |  | [optional] 
**z_score_threshold** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.anomaly_rule_patch_request import AnomalyRulePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyRulePatchRequest from a JSON string
anomaly_rule_patch_request_instance = AnomalyRulePatchRequest.from_json(json)
# print the JSON string representation of the object
print(AnomalyRulePatchRequest.to_json())

# convert the object into a dict
anomaly_rule_patch_request_dict = anomaly_rule_patch_request_instance.to_dict()
# create an instance of AnomalyRulePatchRequest from a dict
anomaly_rule_patch_request_from_dict = AnomalyRulePatchRequest.from_dict(anomaly_rule_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



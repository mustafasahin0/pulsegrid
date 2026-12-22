# AnomalyRuleRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**baseline_window_hours** | **int** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**metric** | **str** |  | 
**monitor_id** | **int** |  | 
**org_id** | **int** |  | 
**z_score_threshold** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.anomaly_rule_read import AnomalyRuleRead

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyRuleRead from a JSON string
anomaly_rule_read_instance = AnomalyRuleRead.from_json(json)
# print the JSON string representation of the object
print(AnomalyRuleRead.to_json())

# convert the object into a dict
anomaly_rule_read_dict = anomaly_rule_read_instance.to_dict()
# create an instance of AnomalyRuleRead from a dict
anomaly_rule_read_from_dict = AnomalyRuleRead.from_dict(anomaly_rule_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



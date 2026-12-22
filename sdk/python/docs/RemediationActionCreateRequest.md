# RemediationActionCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_type** | **str** |  | [optional] [default to 'webhook']
**body_template** | **str** |  | [optional] 
**cooldown_seconds** | **int** |  | [optional] [default to 0]
**enabled** | **bool** |  | [optional] [default to True]
**headers** | **Dict[str, str]** |  | [optional] 
**method** | **str** |  | [optional] [default to 'POST']
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | 
**trigger** | **str** |  | [optional] [default to 'incident_opened']
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.remediation_action_create_request import RemediationActionCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationActionCreateRequest from a JSON string
remediation_action_create_request_instance = RemediationActionCreateRequest.from_json(json)
# print the JSON string representation of the object
print(RemediationActionCreateRequest.to_json())

# convert the object into a dict
remediation_action_create_request_dict = remediation_action_create_request_instance.to_dict()
# create an instance of RemediationActionCreateRequest from a dict
remediation_action_create_request_from_dict = RemediationActionCreateRequest.from_dict(remediation_action_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)



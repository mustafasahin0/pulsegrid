# OrgUpdateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**announcement_banner** | **str** |  | [optional] 
**brand_color** | **str** |  | [optional] 
**logo_url** | **str** |  | [optional] 
**name** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.org_update_request import OrgUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OrgUpdateRequest from a JSON string
org_update_request_instance = OrgUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(OrgUpdateRequest.to_json())

# convert the object into a dict
org_update_request_dict = org_update_request_instance.to_dict()
# create an instance of OrgUpdateRequest from a dict
org_update_request_from_dict = OrgUpdateRequest.from_dict(org_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


